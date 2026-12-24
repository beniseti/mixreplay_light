// Mixlight — compartir una sesión propia desde la vista previa (solo en la web; la usan preview.js y el vídeo).
// Es el mismo enlace público de «Mi cuenta»: lo abre cualquiera, sin cuenta ni contraseña, hasta que su dueño
// deje de compartir. Con ?luces=1 se llega directamente a la sesión con sus luces, en el escenario elegido.

const $ = (id) => document.getElementById(id);

export function setupLink({ t, session, stage, title }) {
  const dlg = $("linkDlg"), known = new Map();          // sesión → enlace que tiene, o null
  async function api(method) {
    const id = session();
    const r = await fetch(`/api/v1/sessions/${id}/share`, { method, credentials: "same-origin", headers: { "X-Requested-With": "rkbx" } });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || r.statusText);
    known.set(id, d.share);
  }
  const load = () => api("GET"), create = () => api("POST");
  function url() {
    const d = known.get(session()), st = stage();
    return d ? `${d.url}?luces=1${st ? "&stage=" + encodeURIComponent(st) : ""}` : null;
  }
  async function copy(button, field) {
    try { await navigator.clipboard.writeText(field.value); button.textContent = t("Copiado"); }
    catch (_) { field.focus(); field.select(); }
  }

  const say = (msg) => { $("lMsg").textContent = msg || ""; $("lMsg").hidden = !msg; };
  function show() {
    const u = url(), q = encodeURIComponent, d = known.get(session());
    $("lOff").hidden = !!u; $("lOn").hidden = !u;
    if (!u) return;
    $("lUrl").value = u; $("lCopy").textContent = t("Copiar enlace");
    $("lWa").href = `https://wa.me/?text=${q(`${title()} ${u}`)}`;
    $("lX").href = `https://x.com/intent/post?text=${q(title())}&url=${q(u)}`;
    $("lFb").href = `https://www.facebook.com/sharer/sharer.php?u=${q(u)}`;
    $("lTg").href = `https://t.me/share/url?url=${q(u)}&text=${q(title())}`;
    $("lViews").textContent = d.views === 1 ? t("1 visita") : t("{n} visitas").replace("{n}", d.views);
  }
  const run = (what) => async () => {
    say(""); $("lCreate").disabled = $("lStop").disabled = true;
    try { await what(); show(); } catch (e) { say(e.message); }
    $("lCreate").disabled = $("lStop").disabled = false;
  };
  $("lCreate").onclick = run(create);
  $("lStop").onclick = () => { if (confirm(t("¿Dejar de compartir? El enlace dejará de funcionar para todos."))) run(() => api("DELETE"))(); };
  $("lCopy").onclick = () => copy($("lCopy"), $("lUrl"));
  $("lClose").onclick = () => dlg.close();
  async function open() {
    $("lOff").hidden = $("lOn").hidden = true;
    dlg.showModal();
    await run(load)();
  }
  return { open, load, create, url, copy };
}
