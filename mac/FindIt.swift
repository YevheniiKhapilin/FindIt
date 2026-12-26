import AppKit
import WebKit

final class FindIt: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    let child = Process()
    let stdinPipe = Pipe()
    let stdoutPipe = Pipe()
    var quitting = false
    var started = false
    var hostPort: Int?
    var window: NSWindow!
    var view: WKWebView!
    let root = Bundle.main.resourceURL!
    let data = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("FindIt")

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.appearance = NSAppearance(named: .darkAqua)
        let menu = NSMenu()
        let main = menu.addItem(withTitle: "FindIt", action: nil, keyEquivalent: "")
        let appMenu = NSMenu()
        appMenu.addItem(withTitle:"Quit FindIt", action:#selector(NSApplication.terminate(_:)), keyEquivalent:"q")
        main.submenu = appMenu
        let edit = NSMenu(title: "Edit")
        for (title,key,action) in [("Undo","z","undo:"),("Cut","x","cut:"),("Copy","c","copy:"),("Paste","v","paste:"),("Select All","a","selectAll:")] {
            edit.addItem(withTitle:title,action:Selector(action),keyEquivalent:key)
        }
        menu.addItem(withTitle:"Edit",action:nil,keyEquivalent:"").submenu = edit
        NSApp.mainMenu = menu
        let screen = NSScreen.main?.visibleFrame.size ?? NSSize(width:1280,height:840)
        window = NSWindow(contentRect:NSRect(x:0,y:0,width:min(1280,screen.width-40),height:min(820,screen.height-58)), styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
        window.minSize=NSSize(width:780,height:560)
        window.title="FindIt"
        window.center()
        window.isReleasedWhenClosed=false
        let config=WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.userContentController.add(self, name:"findit")
        config.mediaTypesRequiringUserActionForPlayback=[]
        view=WKWebView(frame:.zero,configuration:config)
        view.uiDelegate=self
        view.navigationDelegate=self
        window.contentView=view
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        view.loadHTMLString("<body style='display:grid;place-items:center;background:#101112;color:#7cf79b;font:600 23px -apple-system'>Starting FindIt…</body>",baseURL:nil)
        do {
            try FileManager.default.createDirectory(at:data, withIntermediateDirectories:true)
            child.executableURL=root.appendingPathComponent("runtime/bin/python3.12")
            child.arguments=["-E","-s","-B",root.appendingPathComponent("app/server.py").path,"--app"]
            child.environment=ProcessInfo.processInfo.environment.merging(["FINDIT_DATA":data.path]) { _,new in new }
            child.currentDirectoryURL=data
            child.standardInput=stdinPipe
            child.standardOutput=stdoutPipe
            child.standardError=FileHandle.nullDevice
            child.terminationHandler={ _ in DispatchQueue.main.async{if !self.quitting {self.fail("The detector stopped. Reopen FindIt from a fully extracted copy.")}} }
            try child.run()
            DispatchQueue.global().async {
                var lines=""
                while self.child.isRunning {
                    let bytes=self.stdoutPipe.fileHandleForReading.availableData
                    if bytes.isEmpty {break}
                    lines+=String(decoding:bytes,as:UTF8.self)
                    while let i=lines.firstIndex(of:"\n") {
                        let line=String(lines[..<i]);lines.removeSubrange(...i)
                        if line.hasPrefix("FINDIT "),let url=URL(string:String(line.dropFirst(7))),url.host=="127.0.0.1" {
                            DispatchQueue.main.async{
                                self.hostPort=url.port
                                self.started=true
                                self.view.load(URLRequest(url:url))
                            }
                        }
                    }
                }
            }
            DispatchQueue.main.asyncAfter(deadline:.now()+60){
                if !self.started && !self.quitting {self.fail("FindIt could not start. Extract the app and reopen it.")}
            }
        } catch { fail(error.localizedDescription) }
    }
    func fail(_ text:String){
        quitting=true
        let alert=NSAlert()
        alert.messageText="FindIt could not start"
        alert.informativeText=text
        alert.runModal()
        NSApp.terminate(nil)
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool {true}
    func applicationWillTerminate(_ notification: Notification) {
        quitting=true
        try? stdinPipe.fileHandleForWriting.close()
    }
    func userContentController(_ controller:WKUserContentController,didReceive message:WKScriptMessage){
        guard message.frameInfo.isMainFrame, message.frameInfo.securityOrigin.host=="127.0.0.1", message.frameInfo.securityOrigin.port==hostPort else{return}
        let url = message.body as? String == "certificate" ? data.appendingPathComponent("phone/FindIt.cer") : root.appendingPathComponent("app/source.zip")
        NSWorkspace.shared.activateFileViewerSelecting([url])
    }
    func webView(_ webView:WKWebView,decidePolicyFor action:WKNavigationAction,decisionHandler:@escaping(WKNavigationActionPolicy)->Void){
        let url=action.request.url
        decisionHandler(url?.scheme=="about" || (url?.host=="127.0.0.1" && url?.port==hostPort) ? .allow : .cancel)
    }
    func webView(_ webView: WKWebView,runOpenPanelWith parameters:WKOpenPanelParameters, initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping ([URL]?)->Void){
        let panel=NSOpenPanel()
        panel.allowedContentTypes=[.image]
        panel.beginSheetModal(for:window){ result in completionHandler(result == .OK ? panel.urls : nil) }
    }
    func webView(_ webView:WKWebView,requestMediaCapturePermissionFor origin:WKSecurityOrigin,initiatedByFrame frame:WKFrameInfo,type:WKMediaCaptureType,decisionHandler:@escaping(WKPermissionDecision)->Void){
        decisionHandler(origin.host=="127.0.0.1" && origin.port==hostPort && type == .camera && frame.isMainFrame ? .prompt : .deny)
    }
}
let app=NSApplication.shared
let delegate=FindIt()
app.delegate=delegate
app.setActivationPolicy(.regular)
app.run()
