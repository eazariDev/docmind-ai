/* DocMind AI embeddable chat widget.
   Usage on any website:
     <script src="https://your-docmind-host/static/widget.js"
             data-docmind-key="dm_live_…" async></script>
   Use a chat-scoped API key for public websites. */
(function () {
  var script = document.currentScript;
  var origin = new URL(script.src).origin;
  var key = script.getAttribute("data-docmind-key") || "";
  var open = false;

  var button = document.createElement("button");
  button.textContent = "💬 Ask DocMind";
  button.style.cssText = "position:fixed;bottom:22px;right:22px;z-index:99999;" +
    "background:linear-gradient(135deg,#4f46e5,#7c3aed);color:#fff;border:0;" +
    "border-radius:999px;padding:14px 22px;font:700 15px system-ui;cursor:pointer;" +
    "box-shadow:0 12px 32px rgba(79,70,229,.4)";

  var frame = document.createElement("iframe");
  frame.src = origin + "/widget" + (key ? "?key=" + encodeURIComponent(key) : "");
  frame.title = "DocMind AI chat";
  frame.style.cssText = "position:fixed;bottom:86px;right:22px;z-index:99999;" +
    "width:min(400px,calc(100vw - 44px));height:min(600px,calc(100vh - 120px));" +
    "border:1px solid #e4e8f2;border-radius:18px;background:#fff;display:none;" +
    "box-shadow:0 24px 60px rgba(11,16,32,.3)";

  button.onclick = function () {
    open = !open;
    frame.style.display = open ? "block" : "none";
    button.textContent = open ? "✕ Close" : "💬 Ask DocMind";
  };
  document.body.appendChild(frame);
  document.body.appendChild(button);
})();
