import AppKit
import WebKit

@MainActor final class Welcome: NSView {
    let status = NSTextField(labelWithString: "")
    let bar = NSProgressIndicator()
    let button = NSButton(title: "", target: nil, action: nil)
    let folder = NSButton(title: tr("Choose folder…","Ordner wählen …"), target: nil, action: nil)

    init() {
        super.init(frame: NSRect(x: 0, y: 0, width: 720, height: 460))
        wantsLayer = true
        layer?.backgroundColor = NSColor(srgbRed: 0.035, green: 0.066, blue: 0.12, alpha: 1).cgColor
        let icon = NSImageView(image: NSApp.applicationIconImage)
        icon.imageScaling = .scaleProportionallyUpOrDown
        let title = NSTextField(labelWithString: "Emberkin")
        title.font = NSFont(name: "Georgia-Bold", size: 38)
        title.textColor = NSColor(srgbRed: 1, green: 0.88, blue: 0.68, alpha: 1)
        status.alignment = .center
        status.maximumNumberOfLines = 4
        status.lineBreakMode = .byWordWrapping
        status.font = .systemFont(ofSize: 15)
        status.textColor = .white
        bar.minValue = 0
        bar.maxValue = 1
        bar.isIndeterminate = false
        let buttons = NSStackView(views: [folder,button])
        buttons.spacing = 12
        let stack = NSStackView(views: [icon,title,status,bar,buttons])
        stack.orientation = .vertical
        stack.alignment = .centerX
        stack.spacing = 18
        stack.translatesAutoresizingMaskIntoConstraints = false
        addSubview(stack)
        NSLayoutConstraint.activate([
            stack.centerXAnchor.constraint(equalTo: centerXAnchor), stack.centerYAnchor.constraint(equalTo: centerYAnchor),
            icon.widthAnchor.constraint(equalToConstant: 104), icon.heightAnchor.constraint(equalTo: icon.widthAnchor),
            status.widthAnchor.constraint(equalToConstant: 500), bar.widthAnchor.constraint(equalToConstant: 340)
        ])
    }
    required init?(coder: NSCoder) { fatalError() }
    func progress(_ text: String, _ amount: Double) {
        status.stringValue = text
        bar.doubleValue = amount
        bar.isHidden = false
        button.isHidden = true
        folder.isHidden = true
    }
    func prompt(_ text: String, retry: Bool) {
        status.stringValue = text
        button.title = retry ? tr("Try again","Erneut versuchen") : tr("Set up Emberkin","Emberkin einrichten")
        button.isHidden = false
        folder.isHidden = retry
        bar.isHidden = true
    }
}

@main @MainActor final class App: NSObject, NSApplicationDelegate {
    static func main() {
        // CI queries the actual compile-time flag before AppKit or any user data is touched.
        // Optimized Swift can inline short strings such as the test environment variable names.
        if CommandLine.arguments.dropFirst().first == "--build-configuration" {
            #if DEVELOPMENT
            print("development")
            #else
            print("release")
            #endif
            return
        }
        umask(0o077)
        let app = NSApplication.shared
        let delegate = App()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        withExtendedLifetime(delegate) { app.run() }
    }

    let window = NSWindow(contentRect: NSRect(x:0,y:0,width:720,height:460),
                          styleMask: [.titled,.closable,.miniaturizable,.resizable], backing:.buffered, defer:false)
    let welcome = Welcome()
    var statusItem: NSStatusItem?
    var home: URL!
    var browser: Browser?
    var monitor: Task<Void,Never>?
    var activity: NSObjectProtocol?
    var starting = false
    var quitting = false
    var asking = false
    var held: NSAlert?          // why the last logout was called off, or the question about a world that hangs, until it is closed
    var question: NSAlert?      // that question, while it is open
    var offer = Service.Offer()
    var forcing = false
    var disconnected = false
    var lock: Int32 = -1
    var custom = false
    var firstInstall = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        #if DEVELOPMENT
        guard let path = ProcessInfo.processInfo.environment["TEST_HOME"], path.hasPrefix("/") else { exit(2) }
        home = URL(fileURLWithPath:path, isDirectory:true)
        #else
        let support = FileManager.default.urls(for:.applicationSupportDirectory, in:.userDomainMask)[0]
        home = support.appendingPathComponent("Emberkin", isDirectory:true)
        if let saved = UserDefaults.standard.string(forKey:"DataFolder") {
            home = URL(fileURLWithPath:saved, isDirectory:true)
            custom = true
        }
        #endif
        #if DEVELOPMENT
        let parent = home.deletingLastPathComponent()
        #else
        let parent = support   // Same instance lock even when the data volume is missing.
        #endif
        let reopen = Notification.Name((Bundle.main.bundleIdentifier ?? "Emberkin") + ".reopen")
        lock = open(parent.appendingPathComponent(".emberkin-window.lock").path, O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0o600)
        if lock >= 0 && flock(lock, LOCK_EX | LOCK_NB) != 0 {
            DistributedNotificationCenter.default().postNotificationName(reopen, object:nil, userInfo:nil, deliverImmediately:true)
            if let id = Bundle.main.bundleIdentifier {
                NSRunningApplication.runningApplications(withBundleIdentifier:id).first(where: { $0 != .current })?.activate()
            }
            exit(0)
        }
        DistributedNotificationCenter.default().addObserver(self, selector:#selector(reopenWindow(_:)), name:reopen, object:nil)
        menu()
        window.title = "Emberkin"
        window.appearance = NSAppearance(named:.darkAqua)
        window.isReleasedWhenClosed = false
        window.contentMinSize = NSSize(width:600,height:400)
        window.contentView = welcome
        window.center()
        installStatusItem()
        front()
        NSWorkspace.shared.notificationCenter.addObserver(self, selector:#selector(wake),
            name:NSWorkspace.didWakeNotification, object:nil)
        #if DEVELOPMENT
        begin()
        #else
        if !custom && !FileManager.default.fileExists(atPath: home.path) {
            firstInstall = true
            welcome.prompt(home.path, retry:false)
        } else { begin() }
        #endif
    }

    @objc func choose() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        if panel.runModal() == .OK, let folder = panel.url {
            home = folder.appendingPathComponent("Emberkin", isDirectory:true)
            custom = true
            welcome.prompt(home.path, retry:false)
        }
    }

    @objc func begin() {
        guard !starting else { return }
        starting = true
        monitor?.cancel()
        welcome.progress(tr("Preparing Emberkin…","Emberkin wird vorbereitet …"),0.03)
        window.contentView = welcome
        Task { [self] in
            defer { starting = false }
            do {
                guard lock >= 0 else { throw Failure.folder }
                #if DEVELOPMENT
                guard let pub = ProcessInfo.processInfo.environment["TEST_PUBLIC_KEY"], let key = Data(hex:pub),
                      let address = ProcessInfo.processInfo.environment["TEST_SOURCE"], let local = URL(string:address),
                      local.host == "127.0.0.1" else { throw Failure.manifest }
                let source = Feed(stable:local, list:local.appendingPathComponent("releases.json"), tags:local)
                #else
                let key = Data(hex:"756329fd7857e7f7591cd1013c7791701239af980c75370a4a268f76c6926196")!
                let source = Feed.github
                #endif
                let setup = Bootstrap(home:home, source:source, key:key) { [weak self] text, amount in
                    Task { @MainActor in self?.welcome.progress(text, amount) }
                }
                if custom && !firstInstall && !setup.installed() { throw Failure.folder }
                try await setup.run()
                if custom { UserDefaults.standard.set(home.path, forKey:"DataFolder") }
                firstInstall = false
                welcome.progress(tr("Starting the launcher…","Launcher wird gestartet …"),0.95)
                let service = try await Service.start(home)
                show(service)
                watch()
            } catch {
                welcome.prompt((error as? Failure ?? .folder).message, retry:true)
                if firstInstall { welcome.folder.isHidden = false }
            }
        }
    }

    func show(_ service: Service) {
        let first = browser == nil
        let page = Browser(service, close:{ [weak self] in
            self?.quitting = true
            NSApp.terminate(nil)
        }, failed:{ [weak self] in self?.disconnected = true })
        browser = page
        disconnected = false
        let container = NSView(frame:window.contentView!.bounds)
        page.view.frame = container.bounds
        page.view.autoresizingMask = [.width,.height]
        container.addSubview(page.view)
        window.contentView = container
        if first {
            let frame = window.screen?.visibleFrame ?? NSRect(x:0,y:0,width:1220,height:840)
            window.setContentSize(NSSize(width:min(1220,frame.width-40),height:min(800,frame.height-60)))
            window.center()
        }
        window.makeFirstResponder(page.view)
    }

    func awake(_ needed: Bool) {
        if needed && activity == nil {
            activity = ProcessInfo.processInfo.beginActivity(options:[.idleSystemSleepDisabled, .userInitiated],
                                                              reason:"Emberkin world or maintenance")
        } else if !needed, let active = activity {
            ProcessInfo.processInfo.endActivity(active)
            activity = nil
        }
    }

    @objc func wake() { if browser != nil && !starting { watch() } }
    func watch() {
        monitor?.cancel()
        monitor = Task { [self] in
            var gone = 0, silent = 0
            while !Task.isCancelled {
                if let service = await Service.connect(home) {
                    let state = try? await service.status()
                    guard !Task.isCancelled else { return }
                    (gone, silent) = (0, 0)
                    if let state {
                        awake(state.busy)
                        hangs(state.world_hung == true)
                    }
                    // The page itself gets over a slow answer. Loading it again would drop what was typed.
                    if browser?.service != service || disconnected { show(service) }
                } else {
                    guard !Task.isCancelled else { return }
                    // Its own restart after an update takes a moment and lets go of the lock meanwhile.
                    if Service.alive(home) { (gone, silent) = (0, silent + 1) } else { gone += 1 }
                    if !quitting && window.contentView !== welcome && (gone >= 3 || silent >= 15) { stopped(gone > 0) }
                }
                try? await Task.sleep(nanoseconds: 2_000_000_000)
            }
        }
    }

    // Goes on watching: a service that comes back by itself brings its page back.
    func stopped(_ ended: Bool) {
        disconnected = true
        if ended { awake(false) }
        welcome.prompt(ended ? tr("The launcher has stopped.","Der Launcher wurde beendet.")
                             : tr("The launcher does not answer.","Der Launcher antwortet nicht."), retry:true)
        window.contentView = welcome
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if quitting { return .terminateNow }
        // The Dock and a logout or restart send an event and wait for its answer. A cancel calls the logout off,
        // even when nothing runs. The menu does not wait: deferring there could block the task that decides.
        let event = NSAppleEventManager.shared().currentAppleEvent
        let waiting = event != nil, session = Service.endsSession(event)
        // Without a page there is nothing to ask about, but a world of an earlier window may still run.
        if browser == nil && !session { return .terminateNow }
        guard !asking else { return .terminateCancel }
        asking = true
        Task { [self] in
            var farewell = Service.Farewell.go
            if session {
                farewell = await Service.endSession(home)
                quitting = farewell == .go
            } else { quitting = await confirmQuit() }
            asking = false
            if waiting { sender.reply(toApplicationShouldTerminate: quitting) }
            else if quitting { sender.terminate(nil) }
            switch farewell {
            case .go: break
            case .hold(let reason): hold(reason)
            case .ask: askAboutWorld()
            }
        }
        return waiting ? .terminateLater : .terminateCancel
    }

    func ask(_ alert: NSAlert) async -> NSApplication.ModalResponse {
        front()
        return await withCheckedContinuation { result in
            alert.beginSheetModal(for: window) { answer in result.resume(returning: answer) }
        }
    }

    /// The logout is called off already. This only says why, and stands in the way of nothing: an open sheet would
    /// otherwise keep macOS from asking again.
    func hold(_ reason: String) {
        tell(tr("Emberkin has stopped the logout","Emberkin hat das Abmelden angehalten"), reason)
    }

    func tell(_ title: String, _ text: String) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = text
        put(alert)
    }

    /// Shows a sheet in the place of the last one. Closed that way, a question gets no answer.
    func put(_ alert: NSAlert, _ answered: @escaping (NSApplication.ModalResponse) -> Void = { _ in }) {
        if let held { window.endSheet(held.window) }
        alert.window.preventsApplicationTerminationWhenModal = false
        held = alert
        front()
        alert.beginSheetModal(for: window) { [weak self] answer in
            if self?.held === alert { self?.held = nil }
            answered(answer)
        }
    }

    /// The service says every two seconds whether the world hangs. When it has ended after all, the question goes away.
    func hangs(_ hung: Bool) {
        if offer.due(hung, !asking && !forcing) { askAboutWorld() }
        if !hung, let question { window.endSheet(question.window) }
    }

    /// Nothing is ever forced without this answer.
    func askAboutWorld() {
        offer.asked()
        let alert = NSAlert()
        alert.messageText = tr("The game world does not end","Die Spielwelt beendet sich nicht")
        alert.informativeText = tr("The game world was told to save and end more than 3 minutes ago, but it is still running. The logout is on hold.\n\nYou can keep waiting, or force the world to quit. The last minutes of play may then be lost.",
            "Die Spielwelt sollte schon vor mehr als 3 Minuten speichern und sich beenden, läuft aber immer noch. Das Abmelden ist angehalten.\n\nDu kannst weiter warten oder die Welt zum Beenden zwingen. Dabei können die letzten Minuten deines Spiels verloren gehen.")
        alert.alertStyle = .warning
        alert.addButton(withTitle:tr("Keep waiting","Weiter warten"))           // (the first one is the default)
        alert.addButton(withTitle:tr("Force the world to quit","Welt zum Beenden zwingen")).hasDestructiveAction = true
        question = alert
        put(alert) { [weak self] answer in
            if self?.question === alert { self?.question = nil }
            if answer == .alertSecondButtonReturn { self?.forceWorld() }
        }
    }

    func forceWorld() {
        guard !forcing else { return }
        forcing = true
        Task { [self] in
            let answer = await Service.connect(home)?.quit(.force) ?? .failed
            forcing = false
            switch answer {
            case .ended: tell(tr("The game world has been ended","Die Spielwelt ist beendet"),
                tr("The database has closed normally. You can log out now, or start the server again.",
                   "Die Datenbank wurde normal geschlossen. Du kannst dich jetzt abmelden oder den Server wieder starten."))
            case .refused(let reason), .saving(let reason), .hung(let reason): tell(tr("The server is still running","Der Server läuft noch"), reason)
            case .failed: tell(tr("The server is still running","Der Server läuft noch"),
                tr("Emberkin could not end the game world. Check the launcher, then try again.",
                   "Emberkin konnte die Spielwelt nicht beenden. Bitte den Launcher prüfen und es dann noch einmal versuchen."))
            }
        }
    }

    func confirmQuit() async -> Bool {
        guard let service = await Service.connect(home), let state = try? await service.status() else {
            let alert = NSAlert()
            alert.messageText = tr("Launcher status unknown","Launcher-Status unbekannt")
            alert.addButton(withTitle:tr("Close window and quit","Fenster schließen und beenden"))
            alert.addButton(withTitle:tr("Cancel","Abbrechen"))
            return await ask(alert) == .alertFirstButtonReturn
        }
        if state.busy {
            let alert = NSAlert()
            alert.messageText = tr("Emberkin is still running","Emberkin läuft noch")
            let labels = ["db":tr("Database","Datenbank"), "mangosd":tr("World","Welt"),
                          "realmd":tr("Login server","Login-Server"), "proxy":"Proxy", "chat":"Chat"]
            let active = state.services.filter { ["active","activating","deactivating"].contains($0.state) }
                .compactMap { labels[$0.key] }
            alert.informativeText = active.isEmpty ? tr("An operation is in progress.","Ein Vorgang läuft.") : active.joined(separator:", ")
            alert.addButton(withTitle:tr("Leave running","Weiterlaufen lassen"))
            alert.addButton(withTitle:tr("Stop and quit","Stoppen und beenden"))
            alert.addButton(withTitle:tr("Cancel","Abbrechen"))
            switch await ask(alert) {
            case .alertFirstButtonReturn: return true
            case .alertSecondButtonReturn: break
            default: return false
            }
        }
        let alert = NSAlert()
        switch await service.quit() {
        case .ended: return true
        case .refused(let reason), .saving(let reason), .hung(let reason):
            alert.messageText = tr("Emberkin keeps running","Emberkin läuft weiter")
            alert.informativeText = reason
        case .failed:
            alert.messageText = tr("Could not stop safely. Check the launcher and try again.","Sicheres Beenden nicht möglich. Bitte Launcher prüfen und erneut versuchen.")
        }
        _ = await ask(alert)
        return false
    }
    // Keep the regular Dock icon and the retained window as a second way back
    // when the menu bar runs out of space. Closing the window never quits.
    func installStatusItem() {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        let source: NSImage? = NSApp.applicationIconImage
        guard let button = item.button, let icon = source?.copy() as? NSImage else {
            NSStatusBar.system.removeStatusItem(item)
            return
        }
        icon.size = NSSize(width:18, height:18)
        button.image = icon
        button.toolTip = "Emberkin"
        button.target = self
        button.action = #selector(front)
        statusItem = item
    }

    func applicationWillTerminate(_ notification: Notification) {
        if let statusItem { NSStatusBar.system.removeStatusItem(statusItem) }
        monitor?.cancel()
        awake(false)
    }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool { front(); return true }
    @objc func reopenWindow(_ note: Notification) { front() }
    @objc func front() {
        if NSApp.isHidden { NSApp.unhide(nil) }
        window.deminiaturize(nil)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate()
    }
    @objc func reload() { if disconnected { begin() } else { browser?.home() } }
    @objc func zoom(_ item:NSMenuItem) {
        guard let view = browser?.view else { return }
        view.pageZoom = item.tag == 0 ? 1 : min(2.5,max(0.5,view.pageZoom + CGFloat(item.tag) * 0.1))
    }
    @objc func help() { NSWorkspace.shared.open(URL(string:"https://github.com/madosa-dev/Emberkin/blob/main/docs/installation.md")!) }
    func menu() {
        welcome.button.target = self
        welcome.button.action = #selector(begin)
        welcome.folder.target = self
        welcome.folder.action = #selector(choose)
        let main = NSMenu()
        func group(_ title:String) -> NSMenu {
            let menu = NSMenu(title:title)
            main.addItem(withTitle:title, action:nil, keyEquivalent:"").submenu = menu
            return menu
        }
        let app = group("Emberkin")
        app.addItem(withTitle:tr("About Emberkin","Über Emberkin"),action:#selector(NSApplication.orderFrontStandardAboutPanel(_:)),keyEquivalent:"")
        app.addItem(.separator())
        app.addItem(withTitle:tr("Hide Emberkin","Emberkin ausblenden"),action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:tr("Quit Emberkin","Emberkin beenden"),action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let edit = group(tr("Edit","Bearbeiten"))
        for (en,de,sel,key) in [("Undo","Widerrufen","undo:","z"),("Redo","Wiederholen","redo:","Z"),
            ("Cut","Ausschneiden","cut:","x"),("Copy","Kopieren","copy:","c"),("Paste","Einsetzen","paste:","v"),
            ("Select All","Alles auswählen","selectAll:","a")] {
            edit.addItem(withTitle:tr(en,de),action:NSSelectorFromString(sel),keyEquivalent:key)
        }
        let view = group(tr("View","Darstellung"))
        view.addItem(withTitle:tr("Launcher","Launcher"),action:#selector(reload),keyEquivalent:"r").target = self
        for (title,key,tag) in [(tr("Zoom In","Vergrößern"),"+",1),(tr("Zoom Out","Verkleinern"),"-",-1),(tr("Actual Size","Originalgröße"),"0",0)] {
            let item = view.addItem(withTitle:title,action:#selector(zoom(_:)),keyEquivalent:key)
            item.tag = tag
            item.target = self
        }
        let win = group(tr("Window","Fenster"))
        win.addItem(withTitle:tr("Minimize","Im Dock ablegen"),action:#selector(NSWindow.performMiniaturize(_:)),keyEquivalent:"m")
        win.addItem(withTitle:tr("Close","Schließen"),action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        win.addItem(withTitle:"Emberkin",action:#selector(front),keyEquivalent:"1").target = self
        NSApp.windowsMenu = win
        let support = group(tr("Help","Hilfe"))
        support.addItem(withTitle:tr("Installation guide","Installationsanleitung"),action:#selector(help),keyEquivalent:"").target = self
        NSApp.mainMenu = main
    }
}
