"use strict";
const el = (id) => document.getElementById(id);
let session = null;
let expiryTimer, pending;
function clearImage() {
  el("result").hidden = true;
  el("photo").width = el("photo").height = 1;
  el("labels").replaceChildren();
}
function invalidate() {
  pending?.abort();
  pending = null;
  clearImage();
  el("message").textContent = "";
}
function handoff(message = "") {
  const old = session;
  session = null;
  clearTimeout(expiryTimer);
  invalidate();
  el("file").value = "";
  el("password").value = "";
  el("signed").textContent = "";
  el("workspace").hidden = true;
  el("login").hidden = false;
  el("message").textContent = message;
  if (old)
    fetch("/auth/logout", {
      method: "POST",
      headers: { Authorization: "Bearer " + old.access_token },
      keepalive: true,
    }).catch(() => {});
}
async function api(path, signal, options = {}) {
  const headers = new Headers(options.headers);
  if (session) headers.set("Authorization", "Bearer " + session.access_token);
  const res = await fetch(path, {
    ...options,
    headers,
    signal,
    cache: "no-store",
  });
  if (!res.ok) {
    if (res.status === 401 && session && !signal.aborted)
      handoff("Session expired. Sign in again.");
    const retryAfter = Number(res.headers.get("Retry-After")) || 1;
    throw Object.assign(
      new Error(
        res.status === 401
          ? "Check the wearer and password."
          : res.status === 429 && path === "/auth/login"
            ? "Too many sign-in attempts. Try again in " + retryAfter + " s."
            : res.status === 429
              ? "Server busy. Try again in a moment."
              : "Request failed (HTTP " + res.status + ").",
      ),
      { status: res.status, retryAfter },
    );
  }
  return res;
}
el("login").addEventListener("submit", async (e) => {
  e.preventDefault();
  invalidate();
  const task = (pending = new AbortController());
  const username = el("user").value,
    password = el("password").value;
  el("password").value = "";
  try {
    const res = await api("/auth/login", task.signal, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const loggedIn = await res.json();
    if (pending !== task) return;
    session = loggedIn;
    expiryTimer = setTimeout(
      () => handoff("Session expired. Sign in again."),
      Math.max(0, Date.parse(session.expires_at) - Date.now()),
    );
    el("signed").textContent = "Signed in as " + session.user.username;
    el("login").hidden = true;
    el("workspace").hidden = false;
    el("sample").focus();
  } catch (err) {
    if (pending === task) el("message").textContent = err.message;
  }
});
function modeChanged() {
  invalidate();
  el("file").value = "";
  el("method").textContent =
    el("mode").value === "marker"
      ? "Scan an enrolled marker. The sample uses the blue WD’s marker from this study."
      : "Match the drive against twelve reference photos. The sample is a captured study scene. Similar or covered drives can be missed or misidentified.";
}
function jpeg(canvas) {
  return new Promise((resolve, reject) =>
    canvas.toBlob(
      (b) => (b ? resolve(b) : reject(new Error("Could not read this photo."))),
      "image/jpeg",
      0.9,
    ),
  );
}
function draw(frame, tags) {
  const canvas = el("photo");
  canvas.width = frame.width;
  canvas.height = frame.height;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(frame, 0, 0);
  const font = Math.max(
    14,
    Math.round(Math.min(frame.width, frame.height) * 0.045),
  );
  ctx.font = "bold " + font + "px sans-serif";
  ctx.lineWidth = Math.max(2, font / 7);
  const list = el("labels");
  for (const { text, box } of tags) {
    const [x, y, r, b] = box.map(
      (n, i) => n * (i % 2 ? frame.height : frame.width),
    );
    ctx.strokeStyle = "#ffdd62";
    ctx.strokeRect(x, y, r - x, b - y);
    const width = Math.min(canvas.width, ctx.measureText(text).width + 8);
    const left = Math.min(x, canvas.width - width),
      top = Math.max(0, y - font - 7);
    ctx.fillStyle = "#101516";
    ctx.fillRect(left, top, width, font + 7);
    ctx.fillStyle = "white";
    ctx.fillText(text, left + 4, top + font, width - 8);
    const li = document.createElement("li");
    li.textContent = text;
    list.append(li);
  }
  if (!tags.length) {
    const li = document.createElement("li");
    li.textContent = "No enrolled drive recognized.";
    list.append(li);
  }
  el("result").hidden = false;
}
async function analyze(file) {
  if (!session) return;
  invalidate();
  const task = (pending = new AbortController());
  const mode = el("mode").value;
  let bitmap;
  try {
    el("message").textContent = "Identifying drives…";
    const input =
      file ||
      (await (
        await api("/experiment/drives/sample/" + mode, task.signal)
      ).blob());
    bitmap = await createImageBitmap(input);
    const frame = document.createElement("canvas");
    const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
    frame.width = Math.max(1, Math.round(bitmap.width * scale));
    frame.height = Math.max(1, Math.round(bitmap.height * scale));
    frame.getContext("2d").drawImage(bitmap, 0, 0, frame.width, frame.height);
    const body = await jpeg(frame);
    const recognize = () =>
      api("/experiment/drives/" + mode, task.signal, {
        method: "POST",
        headers: { "Content-Type": "image/jpeg" },
        body,
      });
    let response;
    try {
      response = await recognize();
    } catch (err) {
      if (err.status !== 429 || pending !== task) throw err;
      el("message").textContent = "Recognition busy · retrying…";
      const wait = Math.min(5, Math.max(1, err.retryAfter));
      await new Promise((resolve) => setTimeout(resolve, wait * 1000));
      if (pending !== task) return;
      response = await recognize();
    }
    const answer = await response.json();
    const tags = await Promise.all(
      answer.regions.map(async (r) => {
        const obj = await (
          await api(
            "/objects/by-marker/" + encodeURIComponent(r.marker),
            task.signal,
          )
        ).json();
        const notes = await (
          await api(
            "/objects/" + encodeURIComponent(obj.id) + "/annotations?limit=100",
            task.signal,
          )
        ).json();
        return {
          box: r.box,
          text: [
            obj.name || obj.marker_id,
            ...notes.map((n) => n.content),
          ].join(" · "),
        };
      }),
    );
    if (pending !== task) return;
    draw(frame, tags);
    el("message").textContent = tags.length
      ? tags.length +
        " authorized label" +
        (tags.length === 1 ? "" : "s") +
        " displayed."
      : "Photo processed.";
  } catch (err) {
    if (pending === task)
      el("message").textContent =
        err.message || "Could not process this photo.";
  } finally {
    bitmap?.close();
  }
}
el("switch").onclick = () => {
  handoff("Previous image and labels cleared.");
  el("user").focus();
};
el("mode").onchange = modeChanged;
el("sample").onclick = () => analyze(null);
el("file").onchange = (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (file) analyze(file);
};
window.addEventListener("pagehide", () => handoff());
modeChanged();
