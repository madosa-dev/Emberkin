import Foundation
import CryptoKit

@main struct Tests {
    static func reject(_ reason: Failure, _ operation: () throws -> Void) {
        do { try operation(); fatalError("accepted invalid input") }
        catch { precondition(error as? Failure == reason) }
    }
    static func main() async throws {
        umask(0o077)
        let fm = FileManager.default
        let root = URL(fileURLWithPath:fm.currentDirectoryPath)
        let home = root.appendingPathComponent("World A")
        let privateKey = Curve25519.Signing.PrivateKey()
        let key = privateKey.publicKey.rawRepresentation
        var parts = [String:[String:Any]]()
        for name in ["runtime-macos","server-macos","proxy-macos","launcher"] {
            let file = name + (name == "launcher" ? ".tar.gz" : "-arm64.tar.gz")
            let bytes = (try? Data(contentsOf: root.appendingPathComponent(file))) ?? Data([1])
            parts[name] = ["file":file, "size":bytes.count, "sha256":Data(SHA256.hash(data:bytes)).hex,
                           "platform":"macos-arm64","macos":"26.0"]
        }
        func signed() throws -> (Data, Data) {
            let raw = try JSONSerialization.data(withJSONObject:["version":"1.0.0","components":parts])
            return (raw,Data(try privateKey.signature(for:raw).hex.utf8))
        }
        func verify() throws {
            let (raw, sig) = try signed()
            _ = try Manifest.check(raw,sig,key:key)
        }
        let (raw,sig) = try signed()
        let m = try Manifest.check(raw,sig,key:key)
        reject(.signature) { _ = try Manifest.check(raw + Data([32]),sig,key:key) }
        reject(.signature) { _ = try Manifest.check(raw,Data(),key:key) }
        reject(.hash) { try m.components["launcher"]!.verify(root.appendingPathComponent("runtime-macos-arm64.tar.gz")) }
        parts["proxy-macos"]?["platform"] = "linux"
        reject(.noMac, verify)
        parts["proxy-macos"]?["platform"] = "macos-arm64"
        parts["server-macos"]?["macos"] = "99.1"
        reject(.system, verify)
        parts["server-macos"]?["macos"] = "26.0"
        parts["launcher"]?["file"] = "../launcher.tar.gz"
        reject(.manifest, verify)
        parts["runtime-macos"] = nil
        reject(.noMac, verify)
        print("PASS signed bytes, hash, platform, OS, filename and missing components")
        for file in try fm.contentsOfDirectory(atPath:root.path) where file.hasPrefix("bad-") {
            reject(.archive) { try Archive.extract(root.appendingPathComponent(file), to:root.appendingPathComponent(file+"-out")) }
        }
        precondition(!fm.fileExists(atPath: root.appendingPathComponent("escape").path))
        print("PASS unsafe paths, links, types, permissions and collisions")
        let setup = Bootstrap(home:home,source:root,key:key) { _,_ in }
        try raw.write(to:root.appendingPathComponent("manifest.json"))
        try sig.write(to:root.appendingPathComponent("manifest.json.sig"))
        do {
            try await setup.install { name,_ in
                if name == "launcher.tar.gz" { throw CancellationError() }
                return root.appendingPathComponent(name)
            }
            fatalError("interruption ignored")
        } catch is CancellationError {}
        precondition(!fm.fileExists(atPath:home.path))
        // Simulate hard termination after extracting just the runtime.
        try fm.createDirectory(at:setup.stage.appendingPathComponent("install/runtime"),withIntermediateDirectories:true)
        try await setup.install { name,_ in root.appendingPathComponent(name) }
        precondition(setup.ready(home))
        try await setup.install { _,_ in fatalError("offline start made a request") }
        let receipt = try Data(contentsOf:home.appendingPathComponent("run/installed.json"))
        let json = try JSONSerialization.jsonObject(with:receipt) as! [String:Any]
        let hashes = json["components"] as! [String:String]
        precondition(hashes.count == 2 && hashes["launcher"] != nil && hashes["runtime"] != nil)
        try fm.removeItem(at:home.appendingPathComponent(Bootstrap.script))
        do {
            try await setup.install { _,_ in fatalError("replaced existing data") }
            fatalError("damaged installation accepted")
        } catch Failure.folder {}
        print("PASS interruption, recovery, offline start, two receipts and preservation of existing data")
        let h = Handle(port:12345, token:UUID().uuidString, pid:1)
        precondition(h.owns(URL(string:h.origin+"/launcher")!))
        for bad in ["http://localhost:12345/", "http://127.0.0.1:12346/", "https://127.0.0.1:12345/",
                    h.origin+"@example.org/", "http://evil@127.0.0.1:12345/", "file:///etc/", "javascript:alert(1)"] {
            precondition(!h.owns(URL(string:bad)!))
        }
        precondition(!h.external(URL(string:"https://example.org/?q="+h.token)!))
        precondition(h.external(URL(string:"https://example.org/")!))
        print("PASS exact local origin and external links")
    }
}
