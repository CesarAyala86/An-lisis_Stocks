import AppKit
import Foundation

final class Launcher: NSObject, NSApplicationDelegate {
    private var status: NSStatusItem?
    private var server: Process?
    private var stopping = false
    private let development = Bundle.main.object(forInfoDictionaryKey: "SeguimientoMode") as? String == "development"
    private var port: Int { development ? 8766 : 8765 }
    private var address: URL { URL(string: "http://127.0.0.1:\(port)")! }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.title = development ? "Acciones Desarrollo" : "Acciones"
        let menu = NSMenu()
        let open = NSMenuItem(title: development ? "Abrir desarrollo" : "Abrir producción", action: #selector(openBrowser), keyEquivalent: "")
        open.target = self
        menu.addItem(open)
        let quit = NSMenuItem(title: "Cerrar servidor", action: #selector(stop), keyEquivalent: "q")
        quit.target = self
        menu.addItem(quit)
        item.menu = menu
        status = item
        start()
    }

    private func fail(_ message: String) {
        guard !stopping else { return }
        let alert = NSAlert()
        alert.messageText = "No se pudo iniciar producción"
        alert.informativeText = message
        alert.runModal()
        NSApp.terminate(nil)
    }

    private func start() {
        let root = Bundle.main.bundleURL.deletingLastPathComponent().appendingPathComponent("desarrollo")
        guard FileManager.default.fileExists(atPath: root.appendingPathComponent("run.py").path) else {
            fail("Coloca la aplicación junto a la carpeta desarrollo.")
            return
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = ["run.py", development ? "development" : "production"]
        process.currentDirectoryURL = root
        process.standardOutput = FileHandle.nullDevice
        let logs = root.appendingPathComponent("datos/privados")
        do {
            try FileManager.default.createDirectory(at: logs, withIntermediateDirectories: true)
            let log = logs.appendingPathComponent("lanzador.log")
            try Data().write(to: log)
            let handle = try FileHandle(forWritingTo: log)
            process.standardError = handle
        } catch {
            fail("No se pudo preparar el registro local: " + error.localizedDescription)
            return
        }
        process.terminationHandler = { [weak self] task in
            DispatchQueue.main.async {
                guard let self = self, !self.stopping else { return }
                let log = logs.appendingPathComponent("lanzador.log")
                let detail = (try? String(contentsOf: log, encoding: .utf8)) ?? ""
                self.fail(detail.isEmpty ? "El servidor terminó inesperadamente." : detail)
            }
        }
        do {
            try process.run()
            server = process
            waitForServer(attempt: 0)
        } catch {
            fail(error.localizedDescription)
        }
    }

    private func waitForServer(attempt: Int) {
        guard !stopping, server?.isRunning == true else { return }
        guard attempt < 120 else {
            fail("El servidor tardó demasiado en iniciar. Revisa si el puerto \(port) está ocupado.")
            return
        }
        // The child prints its startup only after verifying the approved release.
        // Check the listener belongs to the launched server before opening the page.
        let check = Process()
        check.executableURL = URL(fileURLWithPath: "/usr/sbin/lsof")
        check.arguments = ["-nP", "-iTCP:\(port)", "-sTCP:LISTEN", "-t"]
        let output = Pipe()
        check.standardOutput = output
        check.standardError = FileHandle.nullDevice
        do {
            try check.run()
            check.waitUntilExit()
            let text = String(data: output.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
            let ids = text.split(whereSeparator: { $0.isWhitespace }).compactMap { Int32($0) }
            if let pid = server?.processIdentifier, ids.contains(pid) {
                openBrowser()
                return
            }
        } catch { }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            self?.waitForServer(attempt: attempt + 1)
        }
    }

    @objc private func openBrowser() {
        NSWorkspace.shared.open(address)
    }

    @objc private func stop() {
        stopping = true
        if server?.isRunning == true { server?.terminate() }
        NSApp.terminate(nil)
    }

    func applicationWillTerminate(_ notification: Notification) {
        stopping = true
        if server?.isRunning == true { server?.terminate() }
    }
}

let app = NSApplication.shared
let delegate = Launcher()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
