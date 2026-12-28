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
        let setup = Bootstrap(home:home,source:.github,key:key) { _,_ in }
        try raw.write(to:root.appendingPathComponent("manifest.json"))
        try sig.write(to:root.appendingPathComponent("manifest.json.sig"))
        do {
            try await setup.install { _,name,_ in
                if name == "launcher.tar.gz" { throw CancellationError() }
                return root.appendingPathComponent(name)
            }
            fatalError("interruption ignored")
        } catch is CancellationError {}
        precondition(!fm.fileExists(atPath:home.path))
        // Simulate hard termination after extracting just the runtime.
        try fm.createDirectory(at:setup.stage.appendingPathComponent("install/runtime"),withIntermediateDirectories:true)
        try await setup.install { _,name,_ in root.appendingPathComponent(name) }
        precondition(setup.ready(home))
        try await setup.install { _,_,_ in fatalError("offline start made a request") }
        let receipt = try Data(contentsOf:home.appendingPathComponent("run/installed.json"))
        let json = try JSONSerialization.jsonObject(with:receipt) as! [String:Any]
        let hashes = json["components"] as! [String:String]
        precondition(hashes.count == 2 && hashes["launcher"] != nil && hashes["runtime"] != nil)
        // An update that lost power between its two renames: the only launcher that can repair it is set aside.
        let admin = home.appendingPathComponent("app/contrib/eternity-admin")
        let old = admin.appendingPathExtension("old"), journal = home.appendingPathComponent("run/update-pending.json")
        try fm.moveItem(at:admin, to:old)
        try Data("{}".utf8).write(to:journal)
        try await setup.install { _,_,_ in fatalError("replaced an interrupted update") }
        precondition(setup.ready(home) && !fm.fileExists(atPath:old.path))
        try fm.removeItem(at:journal)
        try fm.removeItem(at:home.appendingPathComponent(Bootstrap.script))
        do {
            try await setup.install { _,_,_ in fatalError("replaced existing data") }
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
        func busy(_ more: String) throws -> Bool {
            try JSONDecoder().decode(Service.State.self, from:Data("{\"services\":[{\"key\":\"db\",\"state\":\"inactive\"}]\(more)}".utf8)).busy
        }
        for job in ["updating","savegame","autosaving","starting","mapdata","macfiles"] {
            let running = try busy(",\"\(job)\":\"1 %\""), idle = try busy(",\"\(job)\":\"\"")
            precondition(running && !idle)
        }
        func working(_ job: String) throws -> Bool {
            try JSONDecoder().decode(Service.State.self, from:Data("{\"services\":[{\"key\":\"mangosd\",\"state\":\"active\"}],\"client_running\":true,\"\(job)\":\"1 %\"}".utf8)).working
        }
        let (update, start) = (try working("updating"), try working("starting"))
        precondition(update && !start)
        print("PASS exact local origin, external links and what counts as busy")
        func answer(_ text: String, _ code: Int, _ request: Service.Request = .plain) -> Service.Quit { Service.answer(Data(text.utf8), code, request) }
        precondition(answer(#"{"ok":true,"message":"Emberkin ist beendet."}"#, 200) == .ended)
        precondition(answer(#"{"ok":false,"message":"Erst das Spiel schließen."}"#, 409) == .refused("Erst das Spiel schließen."))
        precondition(answer(#"{"ok":false,"session":"saving","message":"x"}"#, 409, .session) == .saving("x"))
        precondition(answer(#"{"ok":false,"session":"saving","hung":false,"message":"x"}"#, 409, .session) == .saving("x"))
        precondition(answer(#"{"ok":false,"session":"saving","hung":true,"message":"x"}"#, 409, .session) == .hung("x"))
        // For a logout only "ended" counts, for a forced world only "stopped": "ok" alone says nothing about the world.
        for (request, word, others) in [(Service.Request.session, "ended", ["saving","stopped","Ended",""]), (.force, "stopped", ["saving","ended",""])] {
            precondition(answer("{\"ok\":true,\"session\":\"\(word)\",\"message\":\"x\"}", 200, request) == .ended)
            for other in others { precondition(answer("{\"ok\":true,\"session\":\"\(other)\",\"message\":\"x\"}", 200, request) == .failed) }
            for text in [#"{"ok":true,"message":"x"}"#, #"{"ok":true,"session":null}"#, "{\"ok\":false,\"session\":\"\(word)\",\"message\":\"x\"}"] {
                precondition(answer(text, 200, request) == .failed)
            }
            precondition(answer("{\"ok\":true,\"session\":\"\(word)\",\"message\":\"x\"}", 409, request) == .failed)
        }
        // Asked by itself once for each time the world hangs, and not over another question.
        var offer = Service.Offer()
        let asked = [(false,true),(true,false),(true,true),(true,true),(false,true),(true,true)].map { offer.due($0.0, $0.1) }
        precondition(asked == [false,false,true,false,false,true])
        offer.asked()
        precondition(!offer.due(true, true) && !offer.due(false, true) && offer.due(true, true))
        for (text, code) in [(#"{"ok":false,"message":"  "}"#, 409), (#"{"ok":false}"#, 409), (#"{"ok":false,"message":"x"}"#, 500),
                             (#"{"ok":true}"#, 500), ("<html>", 403), ("", 0)] {
            precondition(answer(text, code) == .failed)
        }
        func event(_ reason: Int?) -> NSAppleEventDescriptor {
            let event = NSAppleEventDescriptor(eventClass:AEEventClass(kCoreEventClass), eventID:AEEventID(kAEQuitApplication),
                targetDescriptor:nil, returnID:AEReturnID(kAutoGenerateReturnID), transactionID:AETransactionID(kAnyTransactionID))
            if let reason { event.setAttribute(NSAppleEventDescriptor(enumCode:OSType(reason)), forKeyword:AEKeyword(kAEQuitReason)) }
            return event
        }
        for reason in [kAELogOut, kAEReallyLogOut, kAERestart, kAEShutDown] { precondition(Service.endsSession(event(Int(reason)))) }
        precondition(!Service.endsSession(nil) && !Service.endsSession(event(nil)) && !Service.endsSession(event(Int(kAEQuitAll))))
        print("PASS the reason for a refusal, and which quit event ends the session")
        try await betas(root, privateKey)
        try await services(root)
    }

    static func betas(_ root: URL, _ privateKey: Curve25519.Signing.PrivateKey) async throws {
        let order = ["2026.12.16","0.9.6","v0.12.0-beta.2","v0.12.0-beta.11","v0.12.0","v0.12.1","0.14.0-beta.1","0.14.0","1.0.0-beta.1"]
        for (low, high) in zip(order, order.dropFirst()) {
            precondition(Listing.order(low)!.lexicographicallyPrecedes(Listing.order(high)!))
        }
        for tag in ["", "v1.0", "1.0.0-rc.1", "1.0.0-beta", "1.0.0-beta.1/../../x", "../1.0.0", "1.0.0 ", "1.0.0\n", "vv1.0.0",
                    "1.0.0?x", "1.0.0%2f", "2026.12.16.2", "99999999999999999999.0.0"] { precondition(Listing.order(tag) == nil) }
        func listed(_ items: [(String, Bool, String)]) throws -> Data {
            try JSONSerialization.data(withJSONObject:items.map { ["tag_name":$0.0, "draft":$0.1, "assets":[["name":$0.2]]] as [String:Any] })
        }
        let newest = try Listing.newest(listed([("v1.1.0-beta.9",false,"manifest.json"), ("v1.1.0-beta.10",false,"manifest.json"),
            ("v1.0.0",false,"manifest.json"), ("v3.0.0",true,"manifest.json"), ("v2.0.0",false,"other"), ("nightly",false,"manifest.json")]))
        precondition(newest == "v1.1.0-beta.10")
        let none = try Listing.newest(Data("[]".utf8))
        precondition(none == nil)
        reject(.manifest) { _ = try Listing.newest(Data("{\"message\":\"rate limit\"}".utf8)) }
        precondition(Feed.github.address(.tag("v1.1.0-beta.10"), "launcher.tar.gz").absoluteString ==
            "https://github.com/madosa-dev/Emberkin/releases/download/v1.1.0-beta.10/launcher.tar.gz")
        print("PASS release order, tags and addresses")

        let fm = FileManager.default, home = root.appendingPathComponent("World C")
        func release(_ version: String, mac: Bool) throws {
            var parts = [String:[String:Any]]()
            for name in ["launcher"] + (mac ? ["runtime-macos","server-macos","proxy-macos"] : []) {
                let file = name + (name == "launcher" ? ".tar.gz" : "-arm64.tar.gz")
                let bytes = (try? Data(contentsOf:root.appendingPathComponent(file))) ?? Data([1])
                parts[name] = ["file":file, "size":bytes.count, "sha256":Data(SHA256.hash(data:bytes)).hex, "platform":"macos-arm64", "macos":"26.0"]
            }
            let raw = try JSONSerialization.data(withJSONObject:["version":version, "components":parts])
            let dir = root.appendingPathComponent("feed")
            try fm.createDirectory(at:dir, withIntermediateDirectories:true)
            try raw.write(to:dir.appendingPathComponent(version+".json"))
            try Data(try privateKey.signature(for:raw).hex.utf8).write(to:dir.appendingPathComponent(version+".json.sig"))
        }
        try release("1.0.0", mac:false)
        try release("1.1.0-beta.1", mac:true)
        try release("1.1.0", mac:true)
        // Returns what was asked for. Files land in the stage by their own names, as the real download puts them.
        func install(stable: String, tag: String, manifest: String, list: Data? = nil) async throws -> [String] {
            var asked = [String]()
            let setup = Bootstrap(home:home, source:.github, key:privateKey.publicKey.rawRepresentation) { _,_ in }
            try await setup.install { place, name, _ in
                var from = root.appendingPathComponent(name)
                switch place {
                case .list:
                    asked.append("list")
                    guard let list else { throw Failure.network }
                    let to = setup.stage.appendingPathComponent(name)
                    try list.write(to:to, options:.withoutOverwriting)
                    return to
                case .stable:
                    asked.append(name)
                    if name.hasPrefix("manifest") { from = root.appendingPathComponent("feed/" + name.replacingOccurrences(of:"manifest", with:stable)) }
                case .tag(let t):
                    asked.append(t + "/" + name)
                    precondition(t == tag)
                    if name.hasPrefix("manifest") { from = root.appendingPathComponent("feed/" + name.replacingOccurrences(of:"manifest", with:manifest)) }
                }
                let to = setup.stage.appendingPathComponent(name)
                try fm.copyItem(at:from, to:to)
                return to
            }
            return asked
        }
        func refused(_ reason: Failure, _ stable: String, _ manifest: String, _ list: Data?) async throws {
            do { _ = try await install(stable:stable, tag:"v1.1.0-beta.1", manifest:manifest, list:list); fatalError("installed") }
            catch let error as Failure { precondition(error == reason) }
            precondition(!fm.fileExists(atPath:home.path) && !fm.fileExists(atPath:root.appendingPathComponent(".emberkin-bootstrap-v1").path))
        }
        let list = try listed([("v1.0.0",false,"manifest.json"), ("v1.1.0-beta.1",false,"manifest.json")])
        try await refused(.network, "1.0.0", "1.1.0-beta.1", nil)
        try await refused(.manifest, "1.0.0", "1.1.0", list)       // signed, but not what the tag says
        try await refused(.noMac, "1.0.0", "1.0.0", list)
        try await refused(.noMac, "1.0.0", "1.0.0", Data("[]".utf8))
        let channel = home.appendingPathComponent("launcher.json")
        let beta = try await install(stable:"1.0.0", tag:"v1.1.0-beta.1", manifest:"1.1.0-beta.1", list:list)
        precondition(beta == ["manifest.json","manifest.json.sig","list"] + ["manifest.json","manifest.json.sig",
            "runtime-macos-arm64.tar.gz","launcher.tar.gz"].map { "v1.1.0-beta.1/" + $0 })
        let written = try JSONSerialization.jsonObject(with:Data(contentsOf:channel)) as? [String:[String:String]]
        precondition(written == ["updates":["channel":"beta"]])
        try fm.removeItem(at:home)
        let stable = try await install(stable:"1.1.0", tag:"", manifest:"")
        precondition(!stable.contains("list") && !fm.fileExists(atPath:channel.path))
        print("PASS beta only when the stable release has no Mac edition, its channel, wrong tags and an unreachable list")
    }

    static func services(_ root: URL) async throws {
        // service.py stands in for the launcher: same lock, same handle, same proof.
        let home = root.appendingPathComponent("World B"), run = home.appendingPathComponent("run")
        let script = home.appendingPathComponent(Bootstrap.script), fm = FileManager.default
        try fm.createDirectory(at:script.deletingLastPathComponent(), withIntermediateDirectories:true)
        try fm.createDirectory(at:home.appendingPathComponent("runtime/python/bin"), withIntermediateDirectories:true)
        try fm.createDirectory(at:run, withIntermediateDirectories:true)
        try fm.copyItem(at:root.appendingPathComponent("service.py"), to:script)
        try fm.createSymbolicLink(atPath:home.appendingPathComponent(Bootstrap.python).path,
                                  withDestinationPath:ProcessInfo.processInfo.environment["PYTHON"]!)
        func process(_ path: String, _ arguments: [String]) throws -> Process {
            let child = Process()
            child.executableURL = URL(fileURLWithPath:path)
            child.arguments = arguments
            child.environment = ["ETERNITY_HOME":home.path]
            try child.run()
            return child
        }
        func started() -> Int { (try? String(contentsOf:run.appendingPathComponent("starts"), encoding:.utf8))?.count ?? 0 }
        func end(_ service: Service) async throws {
            kill(service.handle.pid, SIGKILL)
            while Service.alive(home) { try await Task.sleep(nanoseconds:50_000_000) }
        }

        // After a crash the file stays, and its pid belongs to a stranger by now.
        let stranger = try process("/bin/sleep", ["120"])
        defer { stranger.terminate() }
        let stale = "{\"port\":9,\"token\":\"\(UUID().uuidString)\",\"pid\":\(stranger.processIdentifier)}"
        try Data(stale.utf8).write(to:run.appendingPathComponent("admin.json"))
        precondition(!Service.alive(home))
        let first = try await Service.start(home)
        precondition(first.handle.pid != stranger.processIdentifier && stranger.isRunning && Service.alive(home))
        let again = try await Service.start(home)
        precondition(again == first && started() == 1)
        try await end(first)
        let connected = await Service.connect(home)
        precondition(connected == nil)
        print("PASS start after a crash with a stale process id, and a second start joins the first")

        // One that lives but needs a while is waited for, never doubled.
        try Data("4".utf8).write(to:run.appendingPathComponent("delay"))
        let slow = try process(home.appendingPathComponent(Bootstrap.python).path, [script.path])
        while !Service.alive(home) { try await Task.sleep(nanoseconds:50_000_000) }
        let waited = try await Service.start(home)
        precondition(waited.handle.pid == slow.processIdentifier && started() == 2)
        // A restart by execv lets go of the lock for a moment. Either one may win it.
        kill(waited.handle.pid, SIGHUP)
        while await Service.connect(home) == waited { try await Task.sleep(nanoseconds:10_000_000) }
        let restarted = try await Service.start(home)
        precondition(restarted.id != waited.id)
        try await end(restarted)
        print("PASS slow and restarting services")

        // A logout goes on only when the service says so, or when nothing is there.
        try? fm.removeItem(at:run.appendingPathComponent("delay"))
        func farewell(_ quit: String?) async throws -> (Service.Farewell, Bool) {
            if let quit { try Data(quit.utf8).write(to:run.appendingPathComponent("quit")) }
            let result = await Service.endSession(home)
            return (result, Service.alive(home))
        }
        var before = started()
        let idle = try await farewell(nil)
        precondition(idle == (.go, false) && started() == before)
        let running = try await Service.start(home)
        for (quit, reason) in [(#"409 {"ok":false,"session":"saving","message":"still saving"}"#, "still saving"),
                               (#"409 {"ok":false,"message":"an update runs"}"#, "an update runs"), (#"500 {"ok":false,"message":"x"}"#, nil),
                               (#"200 {"ok":true,"message":"x"}"#, nil), (#"200 {"ok":true,"session":"saving","message":"x"}"#, nil),
                               ("200 nonsense", nil), ("0", nil)] as [(String, String?)] {        // (0: closes without an answer)
            let (result, alive) = try await farewell(quit)
            guard case .hold(let why) = result, alive, reason == nil || why == reason else { fatalError("\(quit): \(result)") }
        }
        let hung = try await farewell(#"409 {"ok":false,"session":"saving","hung":true,"message":"x"}"#)
        precondition(hung == (.ask, true))
        try Data(#"200 {"ok":true,"session":"stopped","message":"x"}"#.utf8).write(to:run.appendingPathComponent("quit"))
        let forced = await running.quit(.force)
        precondition(forced == .ended)
        let body = try String(contentsOf:run.appendingPathComponent("asked"), encoding:.utf8)
        precondition(body == #"{"force": true, "session": true}"#)
        let gone = try await farewell(#"200 {"ok":true,"session":"ended","message":"x"}"#)
        precondition(gone.0 == .go)
        try await end(running)
        // The service died and left a world behind: a new one is asked. One that cannot start holds the logout.
        for (key, delay) in [("mangosd", nil), ("db", nil), ("mangosd", "broken")] as [(String, String?)] {
            let record = run.appendingPathComponent(key + ".json")
            try Data("{\"key\":\"\(key)\",\"pid\":\(stranger.processIdentifier)}".utf8).write(to:record)
            if let delay { try Data(delay.utf8).write(to:run.appendingPathComponent("delay")) }
            before = started()
            let (result, _) = try await farewell(nil)
            if delay == nil {
                precondition(result == .go && started() == before + 1)
                try await end(try await Service.start(home))
            } else { guard case .hold = result else { fatalError("left the world alone") } }
            try fm.removeItem(at:record)
        }
        print("PASS a logout goes on only when world and database have ended")

        try Data("broken".utf8).write(to:run.appendingPathComponent("delay"))
        let began = Date()
        do { _ = try await Service.start(home); fatalError("started a broken launcher") }
        catch Failure.service {}
        precondition(Date().timeIntervalSince(began) < 15)
        print("PASS a launcher that cannot run is reported at once")
    }
}
