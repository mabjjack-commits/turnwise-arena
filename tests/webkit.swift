// Optional macOS integration checks. Run via tests/check_webkit.py.
import AppKit
import WebKit

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let widths = [320, 390, 1024]
let fixtures = ["relay-seat2", "sluice-full", "comparison"]
let tasks = widths.flatMap { w in fixtures.map { name in (w, name) } }

func stop(_ reason: String) -> Never {
    print(reason)
    exit(1)
}

let test = #"""
(() => {
 const ok = (value, name) => { if (!value) throw new Error(name); };
 const find = s => document.querySelector(s);
 const all = s => [...document.querySelectorAll(s)];
 const steps = name => document.body.dispatchEvent(new KeyboardEvent("keydown", {key:name, bubbles:true}));
 const width = () => {
   ok(document.documentElement.scrollWidth <= innerWidth, 'horizontal overflow');
   for (const node of all('button,th,td,.metric,.seat,summary')) {
     if (node.offsetWidth) ok(node.scrollWidth <= node.clientWidth + 1, 'clipped content: '+node.textContent);
   }
 };
 const bar = find('input[type=range]');
 ok(bar && bar.value === '1', 'initial range');
 ok(all('button').every(b => !b.offsetWidth || b.offsetHeight >= 44), 'touch targets');
 ok(performance.getEntriesByType('resource').length === 0, 'subresources');
 width();
 if (find('.stages')) {
   ok(all('.seat').length === 3, 'three seats');
   ok(find('.stages button').getAttribute('aria-pressed') === 'true', 'initial phase');
   if (find('.choices')) {
     ok(!document.body.innerText.includes('True digit'), 'premature result');
     ok(all('.metrics .metric').length === 5, 'other seats must be redacted');
     const pick = find('[aria-label="Vote 1"]');
     pick.focus();
     ok(document.activeElement === pick, 'focus');
     pick.click();
     ok(find('.lesson').textContent.includes('Your vote 1 → group 1 · +5 pts'), 'counterfactual');
     ok(find('.event').textContent.includes('Vote 2  /  True digit 1'), 'unchanged original vote');
     ok(find('.plot table tbody tr:last-child td:last-child').textContent === '0', 'recorded score');
     ok(document.activeElement === find('.primary'), 'focus after guess');
     width();
     find('.lesson button').click();
     ok(find('.choices'), 'reset choices');
   } else {
     ok(all('.identity').map(n => n.textContent).join('/') === 'C · reach/A · reserve/B · select', 'roster');
     ok(all('.metrics .metric').length === 9, 'full private visibility');
   }
   steps('ArrowRight');
   ok(find('.event').textContent.includes('Actions locked'), 'action phase');
   steps('ArrowRight');
   ok(find('.plot tbody').rows.length === 2, 'first result');
   steps('ArrowRight');
   ok(bar.value === '2', 'next round');
   steps('ArrowLeft');
   ok(bar.value === '1' && find('.plot tbody').rows.length === 2, 'previous result');
   steps('End');
   ok(bar.value === bar.max, 'final round');
   ok(find('.plot tbody').rows.length === Number(bar.max)+1, 'all scores');
   find('summary').click();
   width();
   find('.primary').click();
   ok(bar.value === '1', 'restart');
 } else {
   ok(find('table tbody').rows.length === 6, 'rotation count');
   ok(all('.seat button').length === 3, 'identity selectors');
   all('.seat button')[1].click();
   ok(find('.lower h2').textContent.includes('· B'), 'tracked B');
   ok(all('table tbody .tracked').length === 12, 'tracked cells');
   ok(find('.lower table tr:nth-child(1) td:last-child').textContent === '122.10', 'seat mean');
   steps('ArrowRight');
   ok(bar.value === '2', 'next group');
   steps('End');
   ok(bar.value === '10', 'last group');
   width();
   steps('Home');
 }
 bar.value = 2;
 bar.dispatchEvent(new Event('input',{bubbles:true}));
 ok(find('.nav b').textContent.includes('2 /'), 'range input');
 steps('Home');
 width();
 return [innerWidth,document.body.scrollHeight,document.title].join(' · ');
})()
"""#

final class Runner: NSObject, WKNavigationDelegate {
    var index = 0
    var page: WKWebView!
    func next() {
        if index == tasks.count { exit(0) }
        let (width, name) = tasks[index]
        let url = folder.appendingPathComponent(name + ".html")
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        page = WKWebView(frame: NSRect(x: 0, y: 0, width: width, height: 1400), configuration: config)
        page.navigationDelegate = self
        page.loadFileURL(url, allowingReadAccessTo: url)
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        let (width, name) = tasks[index]
        webView.evaluateJavaScript(test) { result, error in
            if let error = error { stop("\(name)/\(width) \((error as NSError).userInfo)") }
            print("PASS", result ?? "unknown")
            self.index += 1
            if ProcessInfo.processInfo.environment["TURNWISE_SNAPSHOTS"] == "1" {
                let options = WKSnapshotConfiguration()
                options.snapshotWidth = NSNumber(value: width / 2)
                webView.takeSnapshot(with: options) { image, error in
                    guard let tiff = image?.tiffRepresentation,
                          let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:])
                        else { stop("Snapshot failed") }
                    try! png.write(to: folder.appendingPathComponent("\(name)-\(width).png"))
                    self.next()
                }
            } else { self.next() }
        }
    }
}

let runner = Runner()
runner.next()
DispatchQueue.main.asyncAfter(deadline: .now()+90) { stop("Timed out") }
app.run()
