// Mixlight — compartir una sesión propia desde la vista previa (solo en la web; la usa preview.js).
// Es el mismo enlace privado de «Mi cuenta»: contraseña, invitados con código por correo y caducidad.
// Con ?luces=1 el invitado llega directamente a la sesión con sus luces.

const $ = (id) => document.getElementById(id);

export function setupLink({ t, session, stage }) {
  const dlg = $("linkDlg");
  const made = new Map();                              // sesión → {url, password}: el servidor no la vuelve a decir
  let limits = null, after = null;
  async function api(method, path, body) {
    const r = await fetch(path, { method, credentials: "same-origin", headers: { "X-Requested-With": "rkbx", ...(body ? { "Content-Type": "application/json" } : {}) }, body: body && JSON.stringify(body) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw Object.assign(new Error(d.error || r.statusText), { status: r.status });
    return d;
  }
  const say = (msg) => { $("lMsg").textContent = msg || ""; $("lMsg").hidden = !msg; };
  $("lForm").onsubmit = async (ev) => {
    ev.preventDefault(); say(""); $("lCreate").disabled = true;
    try {
      const d = await api("POST", `/api/v1/sessions/${session()}/shares`, { days: Number($("lDays").value), guests: $("lGuests").value, declaration: $("lDecl").checked });
      made.set(session(), { url: d.url, password: d.password });
      $("lUrl").value = access().url;
      $("lPw").textContent = d.password;
      $("lForm").hidden = true; $("lDone").hidden = false;
      $("lCopy").textContent = t("Copiar enlace y contraseña");
    } catch (e) { say(e.message); }
    $("lCreate").disabled = false;
  };
  // El último enlace creado para esta sesión, en el escenario elegido ahora
  function access() {
    const d = made.get(session()), st = stage();
    return d ? { url: `${d.url}?luces=1${st ? "&stage=" + encodeURIComponent(st) : ""}`, password: d.password } : null;
  }
  async function copy(button, field, password) {
    try { await navigator.clipboard.writeText(`${field.value}\n${t("Contraseña:")} ${password}`); button.textContent = t("Copiado"); }
    catch (_) { field.focus(); field.select(); }
  }
  $("lCopy").onclick = () => copy($("lCopy"), $("lUrl"), $("lPw").textContent);
  dlg.addEventListener("close", () => { if (after) after(); after = null; });
  $("lClose").onclick = () => dlg.close();
  async function open(done) {
    after = done || null;
    say(""); $("lForm").hidden = false; $("lDone").hidden = true; $("lDecl").checked = false; $("lPlan").hidden = true; $("lCreate").disabled = false;
    dlg.showModal();
    try {
      const me = await api("GET", "/api/v1/me");
      if (me.can_share === false) { $("lPlan").hidden = false; $("lForm").hidden = true; return; }
      if (!limits) {
        limits = (await api("GET", `/api/v1/sessions/${session()}/shares`)).limits;
        const days = [1, 3, 7].filter((n) => n <= limits.max_days);
        $("lDays").replaceChildren(...days.map((n) => new Option(n === 1 ? t("1 día") : t("{n} días").replace("{n}", n), n)));
        $("lDays").value = String(Math.min(limits.default_days, days.at(-1)));
        $("lMax").textContent = limits.max_guests;
      }
    } catch (e) { say(e.message); }
  }
  return { open, access, copy };
}
