import Foundation
import CryptoKit
import CoreServices

struct Handle: Codable, Equatable {
    let port: Int
    let token: String
    let pid: Int32
    var origin: String { "http://127.0.0.1:\(port)" }

    static func read(_ home: URL) -> Handle? {
        let file = home.appendingPathComponent("run/admin.json")
        var info = stat()
        guard lstat(file.path, &info) == 0, info.st_uid == getuid(),
              info.st_mode & S_IFMT == S_IFREG, info.st_mode & 0o077 == 0,
              info.st_size < 4096, let data = try? Data(contentsOf: file),
              let h = try? JSONDecoder().decode(Self.self, from: data),
              (1...65535).contains(h.port), h.pid > 1,
              h.token.wholeMatch(of: /[A-Za-z0-9_-]{24,128}/) != nil else { return nil }
        return h
    }

    func owns(_ url: URL) -> Bool {
        guard url.absoluteString.hasPrefix(origin + "/"), url.host == "127.0.0.1",
              url.port == port, url.user == nil, url.password == nil, url.scheme == "http" else { return false }
        return true
    }

    func external(_ url: URL) -> Bool {
        guard ["http","https"].contains(url.scheme), let host = url.host,
              !host.isEmpty, !host.hasPrefix("127."), !host.contains(":"),
              host != "localhost", url.user == nil, url.password == nil,
              let decoded = url.absoluteString.removingPercentEncoding else { return false }
        return !decoded.contains(token) && !decoded.contains(origin) && !decoded.contains(":\(port)")
    }
}

private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

struct Service: Equatable {
    struct State: Decodable {
        struct Unit: Decodable { let key, state: String }
        let services: [Unit]
        let client_running: Bool?
        let updating, savegame, autosaving, starting, mapdata, macfiles: String?
        let world_hung: Bool?       // told to end at a logout, and still there minutes later
        var running: Bool { services.contains { ["active","activating","deactivating"].contains($0.state) } }
        /// Work that must not be cut off. The server's own start may be.
        var working: Bool { [updating,savegame,autosaving,mapdata,macfiles].contains { !($0 ?? "").isEmpty } }
        var busy: Bool { running || client_running == true || !(starting ?? "").isEmpty || working }
    }

    let handle: Handle
    let id: String
    private static let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.httpCookieStorage = nil
        config.urlCache = nil
        config.connectionProxyDictionary = [:]
        return URLSession(configuration: config, delegate: NoRedirect(), delegateQueue: nil)
    }()

    static func connect(_ home: URL) async -> Service? {
        struct Proof: Decodable { let proof, service_id: String }
        guard let h = Handle.read(home), kill(h.pid, 0) == 0 else { return nil }
        let challenge = UUID().uuidString.lowercased().replacingOccurrences(of: "-", with: "")
        var request = URLRequest(url: URL(string: h.origin + "/api/ping")!, timeoutInterval: 2)
        request.setValue(challenge, forHTTPHeaderField: "X-Emberkin-Challenge")
        guard let (data, _) = try? await session.data(for: request),
              let result = try? JSONDecoder().decode(Proof.self, from: data),
              let proof = Data(hex: result.proof),
              HMAC<SHA256>.isValidAuthenticationCode(proof, authenticating: Data(challenge.utf8),
                                                     using: SymmetricKey(data: Data(h.token.utf8))),
              Handle.read(home) == h else { return nil }
        return Service(handle: h, id: result.service_id)
    }

    /// A running service holds run/admin.lock until its very end, however that comes. The pid in
    /// admin.json proves nothing: after a crash the system may have given it to any other program.
    /// Only looks at the lock and never takes it, so it cannot get in the way of a starting service.
    static func alive(_ home: URL) -> Bool {
        let fd = open(home.appendingPathComponent("run/admin.lock").path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW)
        guard fd >= 0 else { return false }
        defer { close(fd) }
        var lock = flock(l_start: 0, l_len: 0, l_pid: 0, l_type: Int16(F_WRLCK), l_whence: Int16(SEEK_SET))
        return fcntl(fd, F_GETLK, &lock) == 0 && lock.l_type != Int16(F_UNLCK)
    }

    private func call(_ path: String, post body: String? = nil) async throws -> (Data, Int) {
        var request = URLRequest(url: URL(string: handle.origin + path)!, timeoutInterval: body == nil ? 6 : 120)
        request.setValue(handle.token, forHTTPHeaderField: "X-Admin-Token")
        if let body {
            request.httpMethod = "POST"
            request.httpBody = Data(body.utf8)
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let (data, response) = try await Self.session.data(for: request)
        return (data, (response as? HTTPURLResponse)?.statusCode ?? 0)
    }

    func status() async throws -> State {
        let (data, code) = try await call("/api/l/state")
        guard code == 200 else { throw Failure.service }
        return try JSONDecoder().decode(State.self, from: data)
    }

    enum Quit: Equatable { case ended, refused(String), saving(String), hung(String), failed }

    /// What the service is asked to do. `session`: the user logs out, restarts or shuts down. The world stops even with
    /// somebody in it. `force`: the user gives up a world that hangs. The service stays, only the server ends.
    enum Request: String { case plain = "{}", session = #"{"session":true}"#, force = #"{"session":true,"force":true}"#
        /// The word that says it is done. "ok" alone could come from a service that did something else.
        var done: String? { switch self { case .plain: nil; case .session: "ended"; case .force: "stopped" } }
    }

    func quit(_ request: Request = .plain) async -> Quit {
        guard let (data, code) = try? await call("/api/l/quit", post: request.rawValue) else { return .failed }
        return Self.answer(data, code, request)
    }

    static func answer(_ data: Data, _ code: Int, _ request: Request) -> Quit {
        struct Result: Decodable { let ok: Bool; let message, session: String?; let hung: Bool? }
        guard let result = try? JSONDecoder().decode(Result.self, from: data) else { return .failed }
        if code == 200 { return result.ok && (request.done == nil || result.session == request.done) ? .ended : .failed }
        let reason = result.message?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        guard code == 409 && !result.ok && !reason.isEmpty else { return .failed }
        if result.session == "saving" { return result.hung == true ? .hung(reason) : .saving(reason) }
        return .refused(reason)
    }

    /// Whether a logout may go on. Only when the service says that world and database have ended, or when there is
    /// nothing to end. A failed or missing answer is no permission: the logout is called off and can be tried again.
    /// `ask`: the world hangs. The logout is called off just the same, and the user decides about the world.
    enum Farewell: Equatable { case go, hold(String), ask }
    static func endSession(_ home: URL) async -> Farewell {
        let unsure = tr("Emberkin could not make sure that the game world is saved. Check the launcher, then try again.",
                        "Emberkin konnte nicht sicherstellen, dass die Spielwelt gespeichert ist. Bitte den Launcher prüfen und es dann noch einmal versuchen.")
        guard alive(home) || serverMayRun(home) else { return .go }
        // A service that has died leaves the world behind. A new one takes it over and can stop it in the right order.
        guard let service = try? await start(home) else { return .hold(unsure) }
        switch await service.quit(.session) {
        case .ended: return .go
        case .hung: return .ask
        case .refused(let reason), .saving(let reason): return .hold(reason)
        case .failed:
            try? await Task.sleep(nanoseconds: 1_500_000_000)       // (its answer got lost while it ended?)
            return alive(home) || serverMayRun(home) ? .hold(unsure) : .go
        }
    }

    /// When the user is asked about a world that hangs without a new logout: once, until it has ended.
    struct Offer {
        private var made = false
        mutating func due(_ hung: Bool, _ free: Bool) -> Bool {
            if !hung { made = false }
            guard hung && free && !made else { return false }
            made = true
            return true
        }
        mutating func asked() { made = true }
    }

    /// World or database by the records of the service. A process id can belong to a stranger by now: then the service
    /// that is asked finds that out.
    static func serverMayRun(_ home: URL) -> Bool {
        struct Record: Decodable { let pid: Int32 }
        return ["mangosd", "db"].contains { key in
            guard let data = try? Data(contentsOf: home.appendingPathComponent("run/\(key).json")),
                  let record = try? JSONDecoder().decode(Record.self, from: data), record.pid > 1 else { return false }
            return kill(record.pid, 0) == 0
        }
    }

    /// A logout, restart or shutdown names itself in the quit event. The Dock's own "Quit" has no reason.
    static func endsSession(_ event: NSAppleEventDescriptor?) -> Bool {
        guard let reason = event?.attributeDescriptor(forKeyword: AEKeyword(kAEQuitReason))?.enumCodeValue else { return false }
        return [kAELogOut, kAEReallyLogOut, kAERestart, kAEShowRestartDialog, kAEShutDown, kAEShowShutdownDialog]
            .contains { AEEventID($0) == reason }
    }

    static func start(_ home: URL) async throws -> Service {
        if let service = await connect(home) { return service }
        var child: Process?
        for _ in 0..<90 {
            // One that lives but does not answer yet may be starting, restarting or waking up: wait for it.
            // Otherwise start one. Of two at once only the holder of the lock stays, the other ends with 0.
            if child?.isRunning != true && !alive(home) {
                if let child, child.terminationStatus != 0 { throw Failure.service }
                child = try launch(home)
            }
            try await Task.sleep(nanoseconds: 300_000_000)
            if let service = await connect(home) { return service }
        }
        throw Failure.service
    }

    private static func launch(_ home: URL) throws -> Process {
        let child = Process()
        child.executableURL = home.appendingPathComponent(Bootstrap.python)
        child.arguments = ["-u", home.appendingPathComponent(Bootstrap.script).path]
        child.currentDirectoryURL = home
        let tmp = home.appendingPathComponent("run/tmp")
        try FileManager.default.createDirectory(at: tmp, withIntermediateDirectories: true)
        var env = ["ETERNITY_HOME":home.path, "HOME":NSHomeDirectory(), "PATH":"/usr/bin:/bin:/usr/sbin:/sbin",
                   "TMPDIR":tmp.path + "/", "PYTHONNOUSERSITE":"1", "LANG":tr("en_US.UTF-8","de_DE.UTF-8")]
        #if DEVELOPMENT
        env["HOME"] = home.path
        #endif
        child.environment = env
        child.standardInput = FileHandle.nullDevice
        child.standardOutput = FileHandle.nullDevice
        #if !SERVICE_TEST       // (the check shows why a service did not start)
        child.standardError = FileHandle.nullDevice
        #endif
        do { try child.run() } catch { throw Failure.service }
        return child
    }
}
