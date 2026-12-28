import Foundation
import CryptoKit

func tr(_ english: String, _ german: String) -> String {
    Locale.preferredLanguages.first?.hasPrefix("de") == true ? german : english
}

enum Failure: Error {
    case signature, manifest, noMac, system, space, hash, archive, network, folder, service
    var message: String {
        switch self {
        case .signature: return tr("Release signature missing or invalid.", "Die Release-Signatur fehlt oder ist ungültig.")
        case .manifest: return tr("Invalid release details.", "Ungültige Release-Daten.")
        case .noMac: return tr("This release has no complete Mac edition yet.", "Dieses Release hat noch keine vollständige Mac-Version.")
        case .system: return tr("This release needs a newer macOS.", "Dieses Release braucht ein neueres macOS.")
        case .space: return tr("Free at least 3 GB for setup.", "Bitte mindestens 3 GB für die Einrichtung freigeben.")
        case .hash: return tr("Package size or checksum mismatch.", "Paketgröße oder Prüfsumme stimmt nicht.")
        case .archive: return tr("The package could not be unpacked safely.", "Das Paket konnte nicht sicher entpackt werden.")
        case .network: return tr("Cannot fetch the release. Check your connection.", "Release nicht erreichbar. Bitte Verbindung prüfen.")
        case .folder: return tr("Check the installation folder, permissions and path length. Existing data was preserved.", "Installationsordner, Rechte und Pfadlänge prüfen. Vorhandene Daten bleiben erhalten.")
        case .service: return tr("Launcher unavailable. Check the installation and try again.", "Launcher nicht erreichbar. Installation prüfen und erneut versuchen.")
        }
    }
}

extension Data {
    init?(hex: String) {
        guard hex.utf8.count == hex.count, hex.count.isMultiple(of: 2), hex.allSatisfy(\.isHexDigit) else { return nil }
        self.init()
        var i = hex.startIndex
        while i != hex.endIndex {
            let end = hex.index(i, offsetBy: 2)
            guard let byte = UInt8(hex[i..<end], radix: 16) else { return nil }
            append(byte)
            i = end
        }
    }
    var hex: String { map { String(format: "%02x", $0) }.joined() }
}

struct Manifest: Decodable {
    struct Part: Decodable {
        let file: String
        let sha256: String
        let size: Int
        let platform: String?
        let macos: String?

        func verify(_ url: URL) throws {
            let input = try FileHandle(forReadingFrom: url)
            defer { try? input.close() }
            var hash = SHA256(), count = 0
            while let data = try input.read(upToCount: 1 << 20), !data.isEmpty {
                count += data.count
                hash.update(data: data)
            }
            guard count == size, Data(hash.finalize()).hex == sha256 else { throw Failure.hash }
        }
    }
    let version: String
    let components: [String: Part]
    var beta: Bool { version.contains("-beta.") }

    static func check(_ raw: Data, _ signature: Data, key: Data) throws -> Manifest {
        guard let text = String(data: signature, encoding: .utf8),
              let sig = Data(hex: text.trimmingCharacters(in: .whitespacesAndNewlines)), sig.count == 64,
              let pk = try? Curve25519.Signing.PublicKey(rawRepresentation: key),
              pk.isValidSignature(sig, for: raw) else { throw Failure.signature }
        guard let m = try? JSONDecoder().decode(Self.self, from: raw),
              m.version.wholeMatch(of: /v?[0-9]+\.[0-9]+\.[0-9]+(-beta\.[0-9]+)?/) != nil else { throw Failure.manifest }
        for name in ["runtime-macos", "server-macos", "proxy-macos", "launcher"] {
            guard let p = m.components[name] else { throw Failure.noMac }
            let mac = name != "launcher"
            if mac && p.platform != "macos-arm64" { throw Failure.noMac }
            guard p.file == name + (mac ? "-arm64.tar.gz" : ".tar.gz"), p.size > 0, p.size <= 512 << 20,
                  p.sha256.count == 64, Data(hex: p.sha256) != nil else { throw Failure.manifest }
            if name == "server-macos" && p.macos == nil { throw Failure.manifest }
            if let os = p.macos {
                guard os.wholeMatch(of: /[1-9][0-9]{0,3}(\.[0-9]{1,4}){0,2}/) != nil else { throw Failure.manifest }
                let v = os.split(separator: ".").compactMap { Int($0) } + [0,0]
                guard ProcessInfo.processInfo.isOperatingSystemAtLeast(.init(majorVersion: v[0], minorVersion: v[1], patchVersion: v[2])) else { throw Failure.system }
            }
        }
        return m
    }
}

// Every release and pre-release, as the GitHub API lists them.
struct Listing: Decodable {
    struct Asset: Decodable { let name: String }
    let tag_name: String
    let draft: Bool
    let assets: [Asset]

    // Same order as updater.py: a beta comes before its release, dates of December 2026 before everything.
    // Tags of any other form are no releases, and nothing else ever becomes part of an address.
    static func order(_ tag: String) -> [Int]? {
        guard let m = tag.wholeMatch(of: /v?([0-9]{1,9})\.([0-9]{1,9})\.([0-9]{1,9})(?:-beta\.([0-9]{1,9}))?/),
              let major = Int(m.1), let minor = Int(m.2), let patch = Int(m.3) else { return nil }
        let beta = m.4.flatMap { Int($0) }
        return [major >= 2000 ? 0 : 1, major, minor, patch, beta == nil ? 1 : 0, beta ?? 0]
    }

    static func newest(_ raw: Data) throws -> String? {
        guard let all = try? JSONDecoder().decode([Self].self, from: raw) else { throw Failure.manifest }
        return all.filter { !$0.draft && $0.assets.contains { $0.name == "manifest.json" } }
            .compactMap { item in order(item.tag_name).map { (item.tag_name, $0) } }
            .max { $0.1.lexicographicallyPrecedes($1.1) }?.0
    }
}

// Where a file comes from: the newest stable release, the list of all of them, or the release with a tag.
enum Place { case stable, list, tag(String) }

struct Feed {
    let stable, list, tags: URL
    static let github = Feed(stable: URL(string: "https://github.com/madosa-dev/Emberkin/releases/latest/download/")!,
                             list: URL(string: "https://api.github.com/repos/madosa-dev/Emberkin/releases?per_page=50")!,
                             tags: URL(string: "https://github.com/madosa-dev/Emberkin/releases/download/")!)

    func address(_ place: Place, _ name: String) -> URL {
        switch place {
        case .stable: return stable.appendingPathComponent(name)
        case .list: return list
        case .tag(let tag): return tags.appendingPathComponent(tag).appendingPathComponent(name)
        }
    }
}

private final class DownloadLimit: NSObject, URLSessionDownloadDelegate {
    let bytes: Int
    init(_ bytes: Int) { self.bytes = bytes }
    func urlSession(_ session: URLSession, downloadTask: URLSessionDownloadTask,
                    didWriteData count: Int64, totalBytesWritten total: Int64,
                    totalBytesExpectedToWrite expected: Int64) {
        if total > bytes || expected > bytes { downloadTask.cancel() }
    }
    func urlSession(_ session: URLSession, downloadTask: URLSessionDownloadTask,
                    didFinishDownloadingTo location: URL) {}
}

struct Bootstrap {
    static let python = "runtime/python/bin/python3"
    static let script = "app/contrib/eternity-admin/eternity_admin.py"
    let home: URL
    let source: Feed
    let key: Data
    let fm = FileManager.default
    let progress: @Sendable (String, Double) -> Void
    var stage: URL { home.deletingLastPathComponent().appendingPathComponent(".emberkin-bootstrap-v1") }

    func ready(_ base: URL) -> Bool {
        fm.isExecutableFile(atPath: base.appendingPathComponent(Self.python).path) &&
        fm.isExecutableFile(atPath: base.appendingPathComponent("runtime/mysql/bin/mysqld").path) &&
        fm.isReadableFile(atPath: base.appendingPathComponent(Self.script).path) &&
        fm.isReadableFile(atPath: base.appendingPathComponent("run/installed.json").path)
    }

    func installed() -> Bool {
        if ready(home) { return true }
        restore()
        return ready(home)
    }

    // The launcher's update renames a folder to .old and the new one into its place. When the Mac went down in
    // between, the launcher cannot run and roll back. Put back what it needs for that, as its own next try would.
    private func restore() {
        guard fm.fileExists(atPath: home.appendingPathComponent("run/update-pending.json").path), !Service.alive(home) else { return }
        for name in ["runtime/python", "runtime/mysql", "app/contrib/eternity-admin"] {
            let path = home.appendingPathComponent(name).path
            _ = renamex_np(path + ".old", path, UInt32(RENAME_EXCL))
        }
    }

    typealias Fetch = (Place, String, Int) async throws -> URL

    func run() async throws {
        guard home.appendingPathComponent("mysql/run/mysqld.sock").path.utf8.count <= 103 else { throw Failure.folder }
        let session = URLSession(configuration: .ephemeral)
        defer { session.invalidateAndCancel() }
        try await install { place, name, limit in
            do {
                let address = source.address(place, name)
                let (tmp, response) = try await session.download(from: address, delegate: DownloadLimit(limit))
                defer { try? fm.removeItem(at: tmp) }
                guard (response as? HTTPURLResponse)?.statusCode == 200,
                      response.url?.scheme == address.scheme else { throw Failure.network }
                let url = stage.appendingPathComponent(name)
                try fm.moveItem(at: tmp, to: url)
                return url
            } catch { throw Failure.network }
        }
    }

    func install(_ fetch: Fetch) async throws {
        guard ProcessInfo.processInfo.isOperatingSystemAtLeast(.init(majorVersion:26, minorVersion:0, patchVersion:0))
        else { throw Failure.system }
        let parent = home.deletingLastPathComponent()
        guard (try? parent.resourceValues(forKeys: [.volumeIsLocalKey]).volumeIsLocal) == true else { throw Failure.folder }
        if fm.fileExists(atPath: home.path) {
            let info = try fm.attributesOfItem(atPath:home.path)
            guard info[.type] as? FileAttributeType == .typeDirectory,
                  info[.ownerAccountID] as? UInt32 == getuid(),
                  let mode = info[.posixPermissions] as? Int, mode & 0o022 == 0 else { throw Failure.folder }
            if installed() { return }
            guard try fm.contentsOfDirectory(atPath: home.path).isEmpty,
                  try home.resourceValues(forKeys: [.isSymbolicLinkKey]).isSymbolicLink == false else { throw Failure.folder }
        }
        if fm.fileExists(atPath: stage.path) {
            let info = try fm.attributesOfItem(atPath: stage.path)
            guard info[.type] as? FileAttributeType == .typeDirectory,
                  info[.ownerAccountID] as? UInt32 == getuid(),
                  info[.posixPermissions] as? Int == 0o700 else { throw Failure.folder }
            let previous = try fm.contentsOfDirectory(atPath: stage.path)
            let owned = ["install","releases.json","manifest.json","manifest.json.sig","runtime-macos-arm64.tar.gz","launcher.tar.gz"]
            guard previous.allSatisfy(owned.contains) else { throw Failure.folder }
            try fm.removeItem(at: stage)
        }
        guard mkdir(stage.path, 0o700) == 0 else { throw Failure.folder }
        defer { try? fm.removeItem(at: stage) }
        guard let free = try stage.resourceValues(forKeys: [.volumeAvailableCapacityKey]).volumeAvailableCapacity,
              free >= 3_000_000_000 else { throw Failure.space }
        progress(tr("Checking the release…", "Release wird geprüft …"), 0.1)
        func checked(_ place: Place, _ name: String, limit: Int) async throws -> URL {
            let url = try await fetch(place, name, limit)
            guard let size = try url.resourceValues(forKeys: [.fileSizeKey]).fileSize,
                  size <= limit else { throw Failure.hash }
            return url
        }
        func manifest(_ place: Place) async throws -> Manifest {
            for name in ["manifest.json", "manifest.json.sig"] { try? fm.removeItem(at: stage.appendingPathComponent(name)) }
            let raw = try Data(contentsOf: await checked(place, "manifest.json", limit: 4194304))
            let signature = try Data(contentsOf: await checked(place, "manifest.json.sig", limit: 512))
            return try Manifest.check(raw, signature, key: key)
        }
        var place = Place.stable
        let release: Manifest
        do { release = try await manifest(place) } catch Failure.noMac {
            // The Mac edition may so far exist as a beta only.
            let list = try Data(contentsOf: await checked(.list, "releases.json", limit: 16 << 20))
            guard let tag = try Listing.newest(list) else { throw Failure.noMac }
            place = .tag(tag)
            release = try await manifest(place)
            // An older signed manifest under a new tag would be a way back to old gaps.
            guard Listing.order(release.version) == Listing.order(tag) else { throw Failure.manifest }
        }
        let base = stage.appendingPathComponent("install")
        let run = base.appendingPathComponent("run")
        try fm.createDirectory(at: run, withIntermediateDirectories: true)
        var hashes = [String:String]()
        for (name, folder, fraction) in [("runtime-macos","runtime",0.25), ("launcher","app",0.65)] {
            let part = release.components[name]!
            progress(folder == "runtime" ? tr("Downloading the runtime…", "Laufzeit wird geladen …") : tr("Downloading the launcher…", "Launcher wird geladen …"), fraction)
            let url = try await checked(place, part.file, limit: part.size)
            try part.verify(url)
            progress(tr("Unpacking verified files…", "Geprüfte Dateien werden entpackt …"), fraction + 0.15)
            try Archive.extract(url, to: base.appendingPathComponent(folder))
            hashes[folder == "runtime" ? "runtime" : "launcher"] = part.sha256
        }
        let state: [String:Any] = ["version":release.version, "first_version":release.version, "components":hashes]
        try JSONSerialization.data(withJSONObject: state).write(to: run.appendingPathComponent("installed.json"))
        var config = [String:Any]()
        #if DEVELOPMENT
        if let file = ProcessInfo.processInfo.environment["TEST_CONFIG"] {
            config = try JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: file))) as? [String:Any] ?? [:]
        }
        #endif
        if release.beta {
            // Setup in the launcher fetches the rest. On the stable channel it would find no Mac server.
            var updates = config["updates"] as? [String:Any] ?? [:]
            updates["channel"] = "beta"
            config["updates"] = updates
        }
        if !config.isEmpty {
            try JSONSerialization.data(withJSONObject: config).write(to: base.appendingPathComponent("launcher.json"))
        }
        guard ready(base), chmod(base.path, 0o700) == 0 else { throw Failure.archive }
        // One rename commits both packages and the receipt. An existing
        // non-empty directory can never be replaced by this operation.
        guard rename(base.path, home.path) == 0 else { throw Failure.folder }
    }
}
