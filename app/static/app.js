/* DocMind AI — shared browser helpers (no external dependencies). */
window.DocMind = (() => {
  let demoKey = "";
  const demoReady = fetch("/api/v1/demo-session")
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => { if (d) demoKey = d.api_key; })
    .catch(() => {});
  const store = {
    get key() { return localStorage.getItem("docmind_api_key") || demoKey; },
    set key(v) { localStorage.setItem("docmind_api_key", v); },
  };
  async function api(path, options = {}) {
    await demoReady;
    const res = await fetch(path, {
      ...options,
      headers: { "Content-Type": "application/json", "X-API-Key": store.key,
                 ...(options.headers || {}) },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    return data;
  }
  function toast(message) {
    let el = document.querySelector(".toast");
    if (!el) { el = document.createElement("div"); el.className = "toast";
               document.body.appendChild(el); }
    el.textContent = message; el.classList.add("show");
    setTimeout(() => el.classList.remove("show"), 3200);
  }
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  /* Chat component: mountChat({log, form, input, suggestions}) */
  function mountChat({ log, form, input }) {
    let conversationId = null;
    const addMsg = (text, who) => {
      const div = document.createElement("div");
      div.className = `msg ${who}`; div.textContent = text;
      log.appendChild(div); log.scrollTop = log.scrollHeight;
      return div;
    };
    async function ask(question) {
      addMsg(question, "user");
      const typing = addMsg("DocMind is thinking…", "bot");
      typing.classList.add("typing");
      try {
        const data = await api("/api/v1/chat", {
          method: "POST",
          body: JSON.stringify({ question, conversation_id: conversationId }),
        });
        conversationId = data.conversation_id;
        typing.classList.remove("typing");
        typing.textContent = data.answer;
        if (data.citations && data.citations.length) {
          const src = document.createElement("div");
          src.className = "sources";
          src.innerHTML = "<b>Sources</b><br>" + data.citations.map((c, i) =>
            `<span class="chip">[${i + 1}] ${esc(c.title)} · ${c.score}</span>`).join("");
          typing.appendChild(src);
        }
        const fb = document.createElement("div");
        fb.className = "feedback";
        fb.innerHTML = "<span>Was this helpful?</span>";
        [["up", "👍 Yes"], ["down", "👎 No"]].forEach(([rating, label]) => {
          const b = document.createElement("button");
          b.textContent = label;
          b.onclick = async () => {
            try {
              await api(`/api/v1/messages/${data.message_id}/feedback`,
                        { method: "POST", body: JSON.stringify({ rating }) });
              fb.querySelectorAll("button").forEach((x) => x.classList.remove("active"));
              b.classList.add("active");
              toast("Thanks for the feedback");
            } catch (e) { toast(e.message); }
          };
          fb.appendChild(b);
        });
        typing.appendChild(fb);
      } catch (e) {
        typing.classList.remove("typing");
        typing.textContent = `Sorry — ${e.message}`;
      }
      log.scrollTop = log.scrollHeight;
    }
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const q = input.value.trim();
      if (!q) return;
      input.value = ""; ask(q);
    });
    document.querySelectorAll("[data-question]").forEach((b) =>
      b.addEventListener("click", () => ask(b.dataset.question)));
    return { ask };
  }
  return { api, toast, esc, mountChat, store, get DEMO_KEY() { return demoKey; }, demoReady };
})();
