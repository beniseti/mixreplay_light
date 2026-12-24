// Mixlight — guardar y compartir el escenario, y volver a abrir los guardados para seguir editándolos
// (solo en la web; la usa escenario.html).
//
// Tocar el escenario no pide cuenta; guardarlo sí. Si hay que entrar o registrarse, lo hecho se deja en
// este navegador y se recupera al volver (?guardar=1, o ?mis=1 desde «Mis escenarios»). Guardado, el enlace /mixlight/e/<id> lo abre
// cualquiera. La imagen de las redes la dibuja la escena 3D aquí mismo (stage.snapshot).

import { api, toast, t } from "./common.js";

const DRAFT = "mixlight.draft", DRAFT_DAYS = 7;
const $ = (id) => document.getElementById(id);
const en = () => document.documentElement.lang === "en";

export function takeDraft() {
  try {
    const d = JSON.parse(localStorage.getItem(DRAFT) || "null");
    return d && d.layout && Date.now() - d.at < DRAFT_DAYS * 86400e3 ? d : null;
  } catch (_) { return null; }
}
export function saveDraft(layout, name, example) {
  try { localStorage.setItem(DRAFT, JSON.stringify({ layout, name, example, at: Date.now() })); }
  catch (_) { /* sin sitio en el navegador: se pierde al salir */ }
}
const dropDraft = () => { try { localStorage.removeItem(DRAFT); } catch (_) {} };

// ctx: {stage, layout(), example(), current() → {id, name} | null, changed(), open(id) → ¿abierto?,
//       saved({id, name}), removed(id)}. Devuelve {openShare(nombre), openMine()}.
export function setupShare(ctx) {
  const dlg = $("shareDlg"), mine = $("mineDlg");
  let state = null, result = null;

  const keepDraft = () => saveDraft(ctx.layout(), $("shName").value, ctx.example());
  function login(register, back = "guardar") {
    if (back === "guardar" || ctx.changed()) keepDraft(); else dropDraft();
    const next = `${en() ? "/en" : ""}/mixlight/escenario/?${back}=1`;
    location.href = `${en() ? "/en/login" : "/entrar"}?${register ? "registro=1&" : ""}next=${encodeURIComponent(next)}`;
  }
  $("shSignup").onclick = () => login(true);
  $("shSignin").onclick = () => login(false);
  $("mineSignin").onclick = () => login(false, "mis");
  $("shRecheck").onclick = async () => {
    await load();
    if (state && !state.email_confirmed) toast(t("Todavía no está confirmado. Abre el enlace del correo."), "bad");
  };

  function show() {
    const cur = ctx.current(), ready = state.logged_in && state.email_confirmed;
    $("shOut").hidden = state.logged_in;
    $("shUnconfirmed").hidden = !state.logged_in || state.email_confirmed;
    $("shForm").hidden = !ready || !!result;
    $("shDone").hidden = !result;
    $("shSave").textContent = cur ? t("Guardar cambios") : t("Guardar");
    $("shSaveNew").hidden = !cur;
    $("shMsgField").hidden = !$("shSend").checked;
    $("shReply").textContent = t("Te contestamos a {email}.", { email: state.email || "" });
    if (result) showLinks();
  }
  async function load() {
    try { state = await api("stages"); } catch (e) { toast(e.message, "bad"); return false; }
    show();
    showMine();
    return true;
  }

  // --- los guardados: abrir para editar o borrar ---------------------------------------------------
  function showMine() {
    const cur = ctx.current(), list = $("mineList");
    const make = (tag, cls, text = "") => { const el = document.createElement(tag); el.className = cls; el.textContent = text; return el; };
    $("mineOut").hidden = state.logged_in;
    $("mineEmpty").hidden = !state.logged_in || state.stages.length > 0;
    list.textContent = "";
    for (const x of state.stages) {
      const li = document.createElement("li"), what = make("div", "what");
      const pic = make(x.image ? "img" : "div", "pic");
      if (x.image) { const u = new URL(x.image); pic.src = u.pathname + u.search; pic.alt = ""; }
      const notes = [new Date(x.updated_at).toLocaleDateString(en() ? "en-GB" : "es-ES", { day: "numeric", month: "short", year: "numeric" }),
                     x.views === 1 ? t("1 visita") : t("{n} visitas", { n: x.views })];
      if (x.sent) notes.push(t("enviado a Mixlight"));
      if (cur && cur.id === x.id) notes.push(t("abierto ahora"));
      what.append(make("b", "", x.name), make("span", "dim small", notes.join(" · ")));
      const edit = make("button", "btn primary", t("Editar")), del = make("button", "btn", t("Borrar"));
      edit.type = del.type = "button";
      edit.onclick = async () => { if (await ctx.open(x.id)) mine.close(); };
      del.onclick = async () => {
        if (!confirm(t("¿Borrar «{name}»? Su enlace dejará de funcionar.", { name: x.name }))) return;
        try { await api("stages/" + x.id, { method: "DELETE" }); } catch (e) { toast(e.message, "bad"); return; }
        if (result && result.id === x.id) result = null;
        ctx.removed(x.id);
        load();
      };
      li.append(pic, what, edit, del);
      list.appendChild(li);
    }
  }

  async function save(asNew) {
    const name = $("shName").value.trim(), cur = asNew ? null : ctx.current();
    if (!name) { toast(t("Ponle un nombre al escenario"), "bad"); $("shName").focus(); return; }
    for (const id of ["shSave", "shSaveNew"]) $(id).disabled = true;
    try {
      const body = { name, layout: ctx.layout(), image: ctx.stage.snapshot(1200, 630).toDataURL("image/jpeg", 0.85),
                     send: $("shSend").checked, message: $("shMessage").value };
      const r = await api(cur ? "stages/" + cur.id : "stages", { method: cur ? "PUT" : "POST", body });
      result = { ...r, sentNow: body.send };
      dropDraft();
      $("shSend").checked = false; $("shMessage").value = "";
      ctx.saved({ id: r.id, name: r.name });
      await load();
    } catch (e) { toast(t("No se pudo guardar: {error}", { error: e.message }), "bad"); }
    finally { for (const id of ["shSave", "shSaveNew"]) $(id).disabled = false; }
  }
  $("shForm").onsubmit = (ev) => { ev.preventDefault(); save(false); };
  $("shSaveNew").onclick = () => save(true);
  $("shSend").onchange = show;
  $("shAgain").onclick = () => { result = null; show(); };

  // --- enlace guardado: copiar y redes -------------------------------------------------------------
  function showLinks() {
    const url = result.url, text = t("Mira el escenario de luces que he montado con Mixlight: {name}", { name: result.name });
    const q = encodeURIComponent;
    $("shUrl").value = url;
    $("shSent").hidden = !result.sentNow;
    $("shWa").href = `https://wa.me/?text=${q(text + " " + url)}`;
    $("shX").href = `https://x.com/intent/post?text=${q(text)}&url=${q(url)}`;
    $("shFb").href = `https://www.facebook.com/sharer/sharer.php?u=${q(url)}`;
    $("shTg").href = `https://t.me/share/url?url=${q(url)}&text=${q(text)}`;
    $("shMail").href = `mailto:?subject=${q(result.name + " · Mixlight")}&body=${q(text + "\n\n" + url)}`;
    $("shMore").hidden = !navigator.share;
    $("shMore").onclick = () => navigator.share({ title: result.name, text, url }).catch(() => {});
  }
  $("shUrl").onfocus = () => $("shUrl").select();
  $("shCopy").onclick = async () => {
    try { await navigator.clipboard.writeText($("shUrl").value); toast(t("Enlace copiado")); }
    catch (_) { $("shUrl").focus(); toast(t("Copia el enlace con Ctrl+C")); }
  };
  // --- la imagen: compartirla con el menú del dispositivo, copiarla o descargarla --------------------
  function picture() {
    const c = ctx.stage.snapshot(1080, 1080), g = c.getContext("2d");
    g.font = '600 30px Geist, "Segoe UI", system-ui, sans-serif';
    g.fillStyle = "#F2F2F4"; g.textBaseline = "bottom";
    g.shadowColor = "rgba(0,0,0,.8)"; g.shadowBlur = 8;
    g.fillText("Mixlight", 40, 1040);
    g.textAlign = "right"; g.font = '400 24px Geist, "Segoe UI", system-ui, sans-serif';
    g.fillText(`${location.host}/mixlight`, 1040, 1040);
    return c;
  }
  const blobOf = (type) => new Promise((ok, bad) => picture().toBlob((b) => (b ? ok(b) : bad(new Error("canvas"))), type, 0.92));
  const canShareFiles = () => {
    try { return !!navigator.canShare && navigator.canShare({ files: [new File([new Uint8Array(1)], "mixlight.jpg", { type: "image/jpeg" })] }); }
    catch (_) { return false; }
  };
  $("shImageShare").hidden = !canShareFiles();
  $("shImageShare").onclick = async () => {
    try {
      const files = [new File([await blobOf("image/jpeg")], "mixlight.jpg", { type: "image/jpeg" })];
      const text = result ? t("Mira el escenario de luces que he montado con Mixlight: {name}", { name: result.name }) + " " + result.url : "";
      await navigator.share(text ? { files, text } : { files });
    } catch (e) { if (e.name !== "AbortError") toast(t("No se pudo compartir la imagen. Descárgala y súbela tú."), "bad"); }
  };
  $("shImageCopy").hidden = !(window.ClipboardItem && navigator.clipboard && navigator.clipboard.write);
  $("shImageCopy").onclick = async () => {
    try {
      await navigator.clipboard.write([new ClipboardItem({ "image/png": blobOf("image/png") })]);      // los navegadores solo copian PNG
      toast(t("Imagen copiada. Pégala con Ctrl+V donde quieras."));
    } catch (_) { toast(t("No se pudo copiar la imagen. Descárgala."), "bad"); }
  };
  $("shImage").onclick = () => {
    const a = document.createElement("a");
    a.href = picture().toDataURL("image/jpeg", 0.92); a.download = "mixlight.jpg";
    a.click();
  };
  $("shClose").onclick = () => dlg.close();
  $("mineClose").onclick = () => mine.close();
  for (const d of [dlg, mine]) d.addEventListener("click", (ev) => { if (ev.target === d) d.close(); });

  return {
    async openShare(name) {
      result = null;
      const cur = ctx.current();
      $("shName").value = name || (cur ? cur.name : $("shName").value);
      await load();
      if (state && !dlg.open) dlg.showModal();
    },
    async openMine() { if (await load() && !mine.open) mine.showModal(); },
  };
}
