"use strict";
const $ = (id) => document.getElementById(id);
const paths = {
  qr: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h3v3h4v4h-3 M14 20v1 M21 14h.1",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4.5 2.6Q12 12 12 14 M12 17h.1",
  image:
    "M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2 M3 17l5-5 4 4 4-6 5 6 M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0",
  expand: "M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5",
  upload: "M4 15v4q0 2 2 2h12q2 0 2-2v-4 M12 16V3 M7 8l5-5 5 5",
  text: "M4 8V5h16v3 M12 5v15 M8 20h8",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0 M16 16l5 5",
  arrow: "M4 12h16 M13 5l7 7-7 7",
  plus: "M4 12h16 M12 4v16",
  close: "M5 5l14 14 M5 19L19 5",
  camera: "M4 6h10q2 0 2 2v8q0 2-2 2H4q-2 0-2-2V8q0-2 2-2 M16 10l6-4v12l-6-4",
  chevron: "M6 9l6 6 6-6",
  play: "M6 4l13 8-13 8z",
  stop: "M5 5h14v14H5z",
  shield: "M12 2l8 3v6q0 7-8 11Q4 18 4 11V5z M8.5 12l2.5 2.5 5-5",
  code: "M7 6l-6 6 6 6 M17 6l6 6-6 6 M14 3l-4 18",
};
function icon(name) {
  return (
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="' +
    (["play", "stop"].includes(name) ? "currentColor" : "none") +
    '" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    paths[name] +
    '"/></svg>'
  );
}
document
  .querySelectorAll("i[data-icon]")
  .forEach((n) => (n.outerHTML = icon(n.dataset.icon)));
const local = location.hostname === "127.0.0.1",
  token = location.hash.slice(1) || sessionStorage.getItem("pairing");
if (token) {
  sessionStorage.setItem("pairing", token);
  history.replaceState(null, "", location.pathname);
}
const video = $("video"),
  sample = $("sample"),
  stage = $("stage"),
  scene = $("scene"),
  overlay = $("overlay");
const audioCtx = window.AudioContext || window.webkitAudioContext;
let camera = null,
  ready = false,
  photoMode = false,
  photos = [],
  seq = 0,
  generation = 0,
  ws = null;
let literal = false,
  alerted = false,
  alertTimer,
  audio,
  watchdog,
  starting = false,
  cameraGeneration = 0,
  openTimer,
  backgroundTimer,
  presented = 0,
  lastFrameAt = 0;
const canvas = document.createElement("canvas"),
  ctx = canvas.getContext("2d", { willReadFrequently: true });
const tiny = document.createElement("canvas"),
  tc = tiny.getContext("2d", { willReadFrequently: true });
tiny.width = tiny.height = 96;
const mobile = /iPhone|Android|iPad/.test(navigator.userAgent);
const devices = $("devices");
$("phone").hidden = !local;
if (!local)
  $("privacy").textContent =
    "Processed on the paired computer. Nothing recorded.";
function notice(msg) {
  $("notice").textContent = msg;
  $("notice").hidden = false;
  clearTimeout(alertTimer);
  alertTimer = setTimeout(() => ($("notice").hidden = true), 7000);
}
function status(text, good = false) {
  if ($("status").textContent !== text) $("status").textContent = text;
  $("status").classList.toggle("good", good);
}
function fit() {
  let w = camera ? video.videoWidth : sample.naturalWidth,
    h = camera ? video.videoHeight : sample.naturalHeight;
  if (!w || !h) return;
  const scale = Math.min(stage.clientWidth / w, stage.clientHeight / h);
  scene.style.width = w * scale + "px";
  scene.style.height = h * scale + "px";
}
new ResizeObserver(fit).observe(stage);
video.onresize = fit;
sample.onload = fit;
function beep() {
  if (!audio || !$("sound").checked) return;
  const osc = audio.createOscillator(),
    gain = audio.createGain();
  osc.frequency.value = 830;
  osc.connect(gain);
  gain.connect(audio.destination);
  gain.gain.setValueAtTime(0.09, audio.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + 0.19);
  osc.start();
  osc.stop(audio.currentTime + 0.2);
}
$("sound").onchange = () => {
  if ($("sound").checked && audioCtx) {
    audio ??= new audioCtx();
    audio.resume();
    beep();
  }
};
function snapshot(source) {
  tc.drawImage(source, 0, 0, 96, 96);
  return tc.getImageData(0, 0, 96, 96).data;
}
function unchanged(a, b, box) {
  let delta = 0,
    n = 0;
  for (let y = Math.floor(box[1] * 96); y < box[3] * 96; y++)
    for (let x = Math.floor(box[0] * 96); x < box[2] * 96; x++) {
      let k = (y * 96 + x) * 4;
      delta +=
        Math.abs(a[k] - b[k]) +
        Math.abs(a[k + 1] - b[k + 1]) +
        Math.abs(a[k + 2] - b[k + 2]);
      n += 3;
    }
  return n && delta < 28 * n;
}
function draw(detections) {
  overlay.replaceChildren();
  for (const d of detections) {
    if (!d.is_target && !$("others").checked) continue;
    const [x, y, r, b] = d.box,
      el = document.createElement("div"),
      tag = document.createElement("span");
    el.className =
      "box" +
      (d.is_target ? "" : " other") +
      (y * scene.clientHeight < 35 ? " inside" : "");
    Object.assign(el.style, {
      left: x * 100 + "%",
      top: y * 100 + "%",
      width: (r - x) * 100 + "%",
      height: (b - y) * 100 + "%",
    });
    if (d.feature) {
      el.classList.add("feature");
      overlay.append(el);
      continue;
    }
    tag.textContent = d.label[0].toUpperCase() + d.label.slice(1);
    if (d.is_target) {
      const score = document.createElement("b");
      score.textContent = Math.round(d.score * 100) + "%";
      tag.append(score);
    }
    el.append(tag);
    overlay.append(el);
    if (
      tag.getBoundingClientRect().right > scene.getBoundingClientRect().right
    ) {
      tag.style.left = "auto";
      tag.style.right = "-2px";
    }
  }
}
let previous = null;

function refreshBoxes() {
  if (!camera || !previous || document.hidden) return;
  if (
    !video.videoWidth ||
    video.readyState < 2 ||
    performance.now() - previous.at >= 500
  ) {
    previous = null;
    draw([]);
    status("Scanning…");
    return;
  }
  if (!previous.boxes.length) return;
  const current = snapshot(video);
  const valid = previous.boxes.filter((d) =>
    unchanged(previous.pixels, current, d.box),
  );
  if (valid.length !== previous.boxes.length) {
    previous.boxes = valid;
    draw(valid);
    if (!valid.some((d) => d.is_target)) status("Scanning…");
  }
}
setInterval(refreshBoxes, 60);
$("others").onchange = () => search();
$("speed").onchange = () => {
  if (camera) search();
};
document.addEventListener("visibilitychange", () => {
  clearTimeout(backgroundTimer);
  if (!camera || starting) return;
  if (document.hidden) {
    reset();
    status("Paused");
    backgroundTimer = setTimeout(() => {
      if (camera && document.hidden) {
        closeCamera();
        status("Camera stopped");
      }
    }, 30000);
  } else {
    lastFrameAt = performance.now();
    search();
  }
});
function expand(on) {
  document.body.classList.toggle("expanded", on);
  $("expand").setAttribute(
    "aria-label",
    on ? "Exit expanded view" : "Expand view",
  );
  for (const el of document.querySelectorAll("header,aside,footer,#readout"))
    el.inert = on;
}
function reset() {
  generation++;
  clearTimeout(watchdog);
  if (ws) {
    ws.onclose = null;
    ws.close();
    ws = null;
  }
  $("fps").textContent = "";
  previous = null;
  alerted = false;
  draw([]);
}
function closeCamera() {
  const stream = camera;
  camera = null;
  expand(false);
  cameraGeneration++;
  clearTimeout(openTimer);
  clearTimeout(backgroundTimer);
  starting = false;
  devices.disabled = false;
  $("freeze").hidden = $("fps").hidden = true;
  stream?.getTracks().forEach((t) => {
    t.onended = null;
    t.stop();
  });
  video.srcObject = null;
  video.hidden = true;
  sample.hidden = false;
  $("start").innerHTML = icon("play") + "Start camera";
  $("start").classList.remove("stop");
  $("restore").hidden = !sample.src.startsWith("blob:");
  $("choose").hidden = !$("restore").hidden;
  $("badge").classList.remove("live");
  stage.classList.remove("cameraOn");
  setSuggestions(selected.suggestions);
  $("mode").textContent = sample.src.startsWith("blob:")
    ? "Your image"
    : "Sample scene";
  fit();
}
function failure(msg) {
  reset();
  closeCamera();
  status("Search stopped");
  notice(msg);
}
function describe(info) {
  const q = info.details,
    box = $("parsed");
  if (!q || photoMode) {
    box.hidden = true;
    return;
  }
  if (info.diagram) {
    box.hidden = false;
    box.classList.remove("warn");
    box.textContent =
      "Show one drawing on a plain background. The camera can’t see inside a body.";
    return;
  }
  if (info.facial) {
    box.hidden = false;
    box.classList.remove("warn");
    box.textContent =
      "Keep the whole face in view. Left and right follow the picture.";
    return;
  }
  const parts = [
    q.name,
    ...q.colors,
    q.size,
    q.shape !== q.name ? q.shape : "",
  ].filter(Boolean);
  box.hidden =
    parts.length < 2 &&
    !info.blocked &&
    !q.name.includes(" ") &&
    !literal &&
    q.shape !== q.name;
  box.classList.toggle("warn", !!info.blocked);
  box.textContent = info.blocked
    ? q.unsupported.length
      ? "Cannot verify “" +
        q.unsupported.join(" ") +
        "”. Try a reference photo."
      : "Include an object name."
    : parts.join(" · ");
  if (q.size || q.name.includes(" ") || q.shape === q.name) {
    const help = document.createElement("small");
    help.textContent = [
      q.size ? "Size uses box area. Small <5%, large ≥20% of frame." : "",
      q.name.includes(" ")
        ? "Treated as one name. Extra words are not verified separately."
        : "",
      q.name === q.shape ? "Flat shape · score shows contour fit." : "",
    ]
      .filter(Boolean)
      .join(" ");
    box.append(help);
  }
  if (!box.hidden) {
    const edit = document.createElement("button");
    edit.type = "button";
    edit.textContent = "Edit";
    edit.onclick = () => {
      $("label").focus();
      $("label").select();
    };
    box.append(edit);
    if (q.name || info.blocked) {
      const override = document.createElement("button");
      override.type = "button";
      override.textContent = literal ? "Parse details" : "Use as one name";
      override.onclick = () => {
        literal = !literal;
        search();
      };
      box.append(override);
    }
  }
}
async function search(attempt = 0) {
  reset();
  const id = generation;
  if (!ready || starting || (camera && document.hidden)) return;
  if (!token) {
    failure("This link is incomplete. Scan the QR code again.");
    return;
  }
  const label = photoMode ? "My item" : $("label").value.trim();
  document
    .querySelectorAll(".chips button")
    .forEach((b) =>
      b.classList.toggle(
        "active",
        b.textContent.toLowerCase() === label.toLowerCase(),
      ),
    );
  if (!label || (photoMode && !photos.length)) {
    status(photoMode ? "Add a reference photo" : "Enter an object name");
    return;
  }
  if (!camera) {
    try {
      await sample.decode();
    } catch {
      return;
    }
    if (generation !== id) return;
    fit();
  }
  status("Searching…");
  const socket = new WebSocket(
    (local ? "ws://" : "wss://") + location.host + "/stream",
  );
  ws = socket;
  const fresh = () => id === generation;
  function watch() {
    clearTimeout(watchdog);
    watchdog = setTimeout(() => {
      if (fresh())
        failure("No response. Check the computer and Wi-Fi, then start again.");
    }, 25000);
  }
  watch();
  let at,
    pixels,
    sent,
    count = 0,
    rateStart = 0,
    measured = 0,
    lastSentFrame = -1;
  function nextFrame() {
    if (!fresh()) return;
    if (video.requestVideoFrameCallback) {
      video.requestVideoFrameCallback(capture);
    } else requestAnimationFrame(capture);
  }
  function capture() {
    if (!fresh() || socket.readyState !== 1) return;
    const frame = video.requestVideoFrameCallback
      ? presented
      : video.currentTime;
    if (
      camera &&
      (document.hidden || frame === lastSentFrame || video.readyState < 2)
    ) {
      if (!document.hidden) nextFrame();
      return;
    }
    const src = camera ? video : sample;
    const w = camera ? video.videoWidth : sample.naturalWidth,
      h = camera ? video.videoHeight : sample.naturalHeight;
    if (!w || !h) {
      setTimeout(capture, 60);
      return;
    }
    at = performance.now();
    if (camera) {
      lastSentFrame = frame;

      if (!rateStart) rateStart = at;
    }
    sent = ++seq;
    watch();
    const size = camera ? Number($("speed").value) : 640;
    const width = Math.round((w * size) / Math.max(w, h)),
      height = Math.round((h * size) / Math.max(w, h));
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== height) canvas.height = height;
    if (Math.min(canvas.width, canvas.height) < 12) {
      failure("This image is too narrow. Choose another image.");
      return;
    }
    ctx.drawImage(src, 0, 0, canvas.width, canvas.height);
    if (camera) pixels = snapshot(canvas);
    canvas.toBlob(
      (blob) => {
        if (!fresh() || socket.readyState !== 1) return;
        if (!blob) {
          failure("Unable to capture an image. Retry the camera.");
          return;
        }
        const header = new DataView(new ArrayBuffer(12));
        header.setUint32(0, sent);
        header.setFloat64(4, at);
        socket.send(new Blob([header, blob]));
      },
      "image/jpeg",
      0.78,
    );
  }
  socket.onopen = () => {
    if (fresh()) socket.send(token);
  };
  socket.onclose = () => {
    if (fresh()) failure("Connection closed. Check Wi-Fi and reopen FindIt.");
  };
  socket.onmessage = (event) => {
    if (!fresh()) return;
    const data = JSON.parse(event.data);
    if (data.error) {
      if (data.error.startsWith("Another camera") && attempt < 8) {
        socket.onclose = null;
        clearTimeout(watchdog);
        setTimeout(
          () => {
            if (fresh()) search(attempt + 1);
          },
          Math.min(120 * (attempt + 1), 500),
        );
        return;
      }
      failure(data.error);
      return;
    }
    if (data.ready) {
      socket.send(
        JSON.stringify({
          label,
          threshold: +$("confidence").value / 100,
          literal,
          photos: photoMode ? photos : [],
          strict: $("strict").checked,
          size: camera ? Number($("speed").value) : 640,
          others: $("others").checked,
        }),
      );
      return;
    }
    if (data.details) describe(data);
    if (data.blocked) {
      reset();
      status("Edit your description");
      return;
    }
    if (data.configured) {
      capture();
      return;
    }
    if (data.seq !== sent) return;
    count++;
    const live = !!camera;
    if (!live && count < 3) {
      capture();
      return;
    }
    if (live) {
      measured++;
      const elapsed = performance.now() - rateStart;
      if (elapsed >= 1000) {
        $("fps").textContent =
          ((1000 * measured) / elapsed).toFixed(1) + " fps";
        rateStart = performance.now();
        measured = 0;
      }
    }
    const current =
      live && video.readyState >= 2 && data.detections.length
        ? snapshot(video)
        : null;
    const valid = live
      ? data.detections.filter(
          (d) =>
            current &&
            performance.now() - at < 500 &&
            unchanged(pixels, current, d.box),
        )
      : data.detections;
    previous = live ? { at, pixels, boxes: valid } : null;
    draw(valid);
    const hits = valid.filter((d) => d.is_target).length;
    if (hits) {
      const part = valid.find((d) => d.is_target)?.feature;
      const match = part ? part[0].toUpperCase() + part.slice(1) : "Object";
      const plural = part === "iris" ? "irises" : part ? part + "s" : "matches";
      status((hits > 1 ? hits + " " + plural : match) + " found", true);
      if (!alerted) beep();
      alerted = true;
    } else {
      status(live ? "Scanning…" : "No match in this image");
      if (data.state !== "found") alerted = false;
    }
    // Take the newest available frame without waiting another frame interval.
    if (live) capture();
    else {
      clearTimeout(watchdog);
      socket.onclose = null;
      socket.close();
      ws = null;
    }
  };
}
$("form").onsubmit = (e) => {
  e.preventDefault();
  $("label").blur();
  search();
};
$("label").oninput = () => {
  literal = false;
  reset();
  $("parsed").hidden = true;
  status("Press the arrow to search");
};
document.querySelectorAll(".chips button").forEach(
  (b) =>
    (b.onclick = () => {
      $("label").value = b.textContent;
      literal = false;
      search();
    }),
);
$("confidence").oninput = (e) => {
  $("pct").value = e.target.value + "%";
  e.target.style.setProperty("--pct", (e.target.value - 10) * 1.25 + "%");
};
$("confidence").onchange = () => search();
$("strict").onchange = () => search();
function tab(photo) {
  photoMode = photo;
  $("nameTab").setAttribute("aria-pressed", !photo);
  $("photoTab").setAttribute("aria-pressed", photo);
  $("photos").hidden = !photo;
  $("names").hidden = photo;
  search();
}
$("nameTab").onclick = () => tab(false);
$("photoTab").onclick = () => tab(true);
async function listCameras() {
  try {
    const available = (await navigator.mediaDevices.enumerateDevices()).filter(
      (d) => d.kind === "videoinput" && d.deviceId,
    );
    const active =
      camera?.getVideoTracks()[0]?.getSettings().deviceId || devices.value;
    devices.replaceChildren(
      new Option(mobile ? "Back camera" : "Default camera", ""),
    );
    if (mobile) devices.add(new Option("Front camera", "front"));
    available.forEach((d, i) =>
      devices.add(new Option(d.label || "Camera " + (i + 1), d.deviceId)),
    );
    if ([...devices.options].some((o) => o.value === active))
      devices.value = active;
  } catch {}
}
async function start() {
  if (starting || !ready) return;
  if (photoMode && !photos.length) {
    notice("Add a photo of your item first.");
    return;
  }
  if (!photoMode && !$("label").value.trim()) {
    $("label").focus();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    notice(
      "Camera unavailable. Check the certificate and reopen in Safari or Chrome.",
    );
    return;
  }
  reset();
  closeCamera();
  starting = true;
  const session = cameraGeneration;
  status("Opening camera…");
  devices.disabled = true;
  $("start").textContent = "Cancel";
  openTimer = setTimeout(() => {
    if (session === cameraGeneration && starting)
      failure("Camera timed out. Check permission and try again.");
  }, 20000);
  const id = devices.value;
  try {
    const constraints = {
      width: { ideal: 1280 },
      height: { ideal: 720 },
      frameRate: { ideal: 60 },
      ...(id && id !== "front"
        ? { deviceId: { exact: id } }
        : { facingMode: { ideal: id === "front" ? "user" : "environment" } }),
    };
    const stream = await navigator.mediaDevices.getUserMedia({
      video: constraints,
      audio: false,
    });
    if (session !== cameraGeneration || document.hidden) {
      stream.getTracks().forEach((track) => track.stop());
      if (session === cameraGeneration) {
        closeCamera();
        status("Camera stopped");
      }
      return;
    }
    camera = stream;
    const track = stream.getVideoTracks()[0];
    if (!track || track.readyState === "ended")
      throw new Error("Missing video");
    track.onended = () => {
      if (session === cameraGeneration)
        failure("Camera disconnected. Select another camera and start again.");
    };
    video.srcObject = stream;
    video.hidden = false;
    sample.hidden = true;
    await video.play();
    if (session !== cameraGeneration) return;
    if (document.hidden) {
      closeCamera();
      status("Camera stopped");
      return;
    }
    clearTimeout(openTimer);
    starting = false;
    devices.disabled = false;
    // Count presented frames. A running playback clock can advance between exposures.
    presented = 0;
    lastFrameAt = performance.now();
    function onFrame(now, info) {
      if (session !== cameraGeneration) return;
      if (
        !track.muted &&
        video.readyState >= 2 &&
        info.presentedFrames !== presented
      ) {
        presented = info.presentedFrames;
        lastFrameAt = now;
      }
      video.requestVideoFrameCallback(onFrame);
    }
    video.requestVideoFrameCallback?.(onFrame);
    $("freeze").hidden = $("fps").hidden = false;
    $("start").innerHTML = icon("stop") + "Stop camera";
    $("start").classList.add("stop");
    $("badge").classList.add("live");
    stage.classList.add("cameraOn");
    setSuggestions(["Eyes", "Mouth", "Box", "Vehicle"]);
    $("mode").textContent = "Live camera";
    $("choose").hidden = $("restore").hidden = true;
    fit();
    listCameras();
    search();
  } catch (e) {
    if (session !== cameraGeneration) return;
    listCameras();
    failure(
      e.name === "NotAllowedError" || e.name === "SecurityError"
        ? "Camera access denied. Allow camera access in system or browser settings and retry."
        : e.name === "OverconstrainedError"
          ? "Selected camera unavailable. Choose a different camera."
          : e.name === "NotFoundError"
            ? "No camera found. Connect a camera or open an image."
            : "Camera unavailable. Close other camera apps or select another camera.",
    );
  }
}
navigator.mediaDevices?.addEventListener?.("devicechange", listCameras);
let videoClock = -1;
setInterval(() => {
  if (!camera || starting || document.hidden) return;
  const now = performance.now();
  if (
    !video.requestVideoFrameCallback &&
    video.currentTime !== videoClock &&
    video.readyState >= 2 &&
    !camera.getVideoTracks()[0]?.muted
  ) {
    videoClock = video.currentTime;
    lastFrameAt = now;
  } else if (now - lastFrameAt > 5500) {
    failure(
      "The camera stopped sending frames. Reconnect it or select another camera.",
    );
  }
}, 1000);
devices.onchange = () => {
  if (camera) start();
};
$("start").onclick = () => {
  if (camera || starting) {
    reset();
    closeCamera();
    search();
  } else start();
};
window.addEventListener("pagehide", () => {
  reset();
  closeCamera();
  photos = [];
  $("thumbs").replaceChildren();
});
$("expand").onclick = () =>
  expand(!document.body.classList.contains("expanded"));
$("exitLive").onclick = () => $("start").click();
$("freeze").onclick = () => {
  if (!camera || video.readyState < 2) return;
  const session = cameraGeneration;
  const still = document.createElement("canvas");
  still.width = video.videoWidth;
  still.height = video.videoHeight;
  still.getContext("2d").drawImage(video, 0, 0);
  still.toBlob(
    (blob) => {
      if (session !== cameraGeneration) return;
      if (!blob) {
        notice("Frame unavailable. Try again.");
        return;
      }
      reset();
      closeCamera();
      loadStill(URL.createObjectURL(blob));
    },
    "image/jpeg",
    0.95,
  );
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") expand(false);
});
function show(id) {
  for (const el of $("dialog").querySelectorAll(":scope > div"))
    el.hidden = el.id !== id;
  $("dialog").setAttribute("aria-label", $(id).querySelector("h2").textContent);
  $("dialog").showModal();
}
document.querySelector(".close").onclick = () => $("dialog").close();
$("help").onclick = () => show("helpText");
$("choose").onclick = () => $("still").click();
const scenes = [
  {
    file: "desk.png",
    name: "Headphones",
    alt: sample.alt,
    suggestions: ["Notebook", "Cup", "Laptop", "Sunglasses"],
  },
  {
    file: "coffee.png",
    name: "Cup",
    alt: "Red coffee cup surrounded by a croissant, book, banana and glasses",
    suggestions: ["Banana", "Book", "Croissant", "Glasses"],
  },
  {
    file: "camera.png",
    name: "Camera",
    alt: "Camera with a phone, bag, sunglasses and an orange",
    suggestions: ["Phone", "Bag", "Orange", "Sunglasses"],
  },
];
let selected = scenes[0];
const chips = document.querySelectorAll(".chips button");
function setSuggestions(words) {
  chips.forEach((chip, i) => {
    chip.textContent = words[i];
    chip.classList.toggle(
      "active",
      words[i].toLowerCase() === $("label").value.trim().toLowerCase(),
    );
  });
}
for (const scene of scenes) {
  const button = document.createElement("button");
  button.title = "Try " + scene.name.toLowerCase();
  button.setAttribute("aria-label", button.title);
  button.setAttribute("aria-pressed", scene === selected);
  const preview = new Image();
  preview.alt = "";
  preview.src = scene.file;
  button.append(preview);
  button.onclick = () => {
    selected = scene;
    for (const other of $("samples").children)
      other.setAttribute("aria-pressed", other === button);
    $("label").value = scene.name;
    setSuggestions(scene.suggestions);
    literal = false;
    loadStill(scene.file);
  };
  $("samples").append(button);
}
async function loadStill(url) {
  reset();
  const id = generation;
  const custom = url.startsWith("blob:");
  if (sample.src.startsWith("blob:")) URL.revokeObjectURL(sample.src);
  sample.src = url;
  sample.alt = custom ? "Your image" : selected.alt;
  $("mode").textContent = custom ? "Your image" : "Sample scene";
  $("restore").hidden = !custom;
  $("choose").hidden = custom;
  try {
    await sample.decode();
  } catch {
    if (generation !== id) return;
    if (custom) {
      notice("Try a JPEG or PNG image.");
      loadStill(selected.file);
    } else status("Sample unavailable. Choose another image.");
    return;
  }
  if (generation === id) search();
}
$("still").onchange = (e) => {
  if (e.target.files[0]) loadStill(URL.createObjectURL(e.target.files[0]));
  e.target.value = "";
};
$("restore").onclick = () => loadStill(selected.file);
let box, anchor, ref;
const crop = $("crop"),
  cc = crop.getContext("2d");
function renderCrop() {
  cc.drawImage(ref, 0, 0);
  cc.fillStyle = "#0007";
  cc.fillRect(0, 0, crop.width, crop.height);
  const [x, y, r, b] = box.map(
    (n, i) => n * (i % 2 ? crop.height : crop.width),
  );
  cc.drawImage(ref, x, y, r - x, b - y, x, y, r - x, b - y);
  cc.strokeStyle = "#53ff85";
  cc.lineWidth = Math.max(crop.width, crop.height) / 160;
  cc.strokeRect(x, y, r - x, b - y);
}
function point(e) {
  const rect = crop.getBoundingClientRect();
  return [
    (e.clientX - rect.x) / rect.width,
    (e.clientY - rect.y) / rect.height,
  ].map((n) => Math.max(0, Math.min(1, n)));
}
crop.onkeydown = (e) => {
  if (!e.key.startsWith("Arrow")) return;
  e.preventDefault();
  const i = ["ArrowUp", "ArrowDown"].includes(e.key) ? 1 : 0;
  let amount = ["ArrowLeft", "ArrowUp"].includes(e.key) ? -0.02 : 0.02;
  amount = Math.min(1 - box[i + 2], amount);
  if (e.shiftKey) box[i + 2] = Math.max(box[i] + 0.04, box[i + 2] + amount);
  else {
    amount = Math.max(-box[i], amount);
    box[i] += amount;
    box[i + 2] += amount;
  }
  renderCrop();
};
crop.onpointerdown = (e) => {
  anchor = point(e);
  crop.setPointerCapture(e.pointerId);
};
crop.onpointermove = (e) => {
  if (!anchor) return;
  const [x, y] = anchor,
    [r, b] = point(e);
  box = [Math.min(x, r), Math.min(y, b), Math.max(x, r), Math.max(y, b)];
  if (box[2] > box[0] && box[3] > box[1]) renderCrop();
};
crop.onpointerup = crop.onpointercancel = () => (anchor = null);
$("add").onclick = () => $("reference").click();
$("reference").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = "";
  const image = new Image();
  image.src = URL.createObjectURL(file);
  try {
    await image.decode();
    $("cropText").querySelector("p").textContent =
      "Drag to select your item. Use arrow keys to move the box or Shift and arrows to resize it.";
    ref = document.createElement("canvas");
    const ratio = 800 / Math.max(image.width, image.height);
    if (Math.min(image.width, image.height) * ratio < 12)
      throw new Error("Too narrow");
    crop.width = ref.width = Math.round(image.width * ratio);
    crop.height = ref.height = Math.round(image.height * ratio);
    ref.getContext("2d").drawImage(image, 0, 0, ref.width, ref.height);
    box = [0.1, 0.1, 0.9, 0.9];
    renderCrop();
    show("cropText");
  } catch {
    notice("Choose a JPEG or PNG photo.");
  } finally {
    URL.revokeObjectURL(image.src);
  }
};
function thumbs() {
  $("thumbs").replaceChildren();
  $("add").hidden = photos.length >= 10;
  photos.forEach((p, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.title = "Remove photo " + (i + 1);
    b.setAttribute("aria-label", b.title);
    b.innerHTML = icon("close");
    const img = new Image();
    img.alt = "";
    img.src = "data:image/jpeg;base64," + p.jpeg;
    b.append(img);
    b.onclick = () => {
      photos.splice(i, 1);
      thumbs();
    };
    $("thumbs").append(b);
  });
  search();
}
$("save").onclick = () => {
  if (box[2] - box[0] < 0.03 || box[3] - box[1] < 0.03) {
    $("cropText").querySelector("p").textContent =
      "Draw a larger box around your item.";
    return;
  }
  photos.push({ box, jpeg: ref.toDataURL("image/jpeg", 0.84).split(",")[1] });
  $("dialog").close();
  thumbs();
};
$("dialog").onclose = () => {
  ref = null;
  crop.width = 1;
};
const bridge = window.webkit?.messageHandlers?.findit;
$("source").onclick = () => {
  if (bridge) bridge.postMessage("source");
  else location.href = "/source.zip";
};
async function sharing(action) {
  const response = await fetch("/phone/" + action, {
    method: "POST",
    headers: { "X-Findit": token },
  });
  const info = await response.json();
  if (!response.ok) throw Error(info.detail || "Could not connect.");
  return info;
}
$("phone").onclick = async () => {
  reset();
  if (camera || starting) closeCamera();
  status("Ready for phone");
  try {
    const data = await sharing("start");
    $("qr").src = "data:image/png;base64," + data.qr;
    $("qr").hidden = false;
    $("phone").innerHTML = icon("qr") + "Phone sharing on";
    $("address").textContent = data.host;
    $("certificate").textContent = bridge
      ? "Show certificate in Finder"
      : "Save certificate";
    show("pairText");
  } catch (e) {
    notice(e.message);
  }
};
$("certificate").onclick = async () => {
  if (bridge) {
    bridge.postMessage("certificate");
    return;
  }
  try {
    const response = await fetch("/phone/certificate", {
      method: "POST",
      headers: { "X-Findit": token },
    });
    if (!response.ok) throw Error();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await response.blob());
    a.download = "FindIt.cer";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  } catch {
    notice("Could not save the certificate. Reconnect your phone.");
  }
};
$("unpair").onclick = async () => {
  try {
    await sharing("stop");
  } catch {
    notice("Could not stop sharing. Quit FindIt to disconnect.");
    return;
  }
  $("phone").innerHTML = icon("qr") + "Connect phone";
  $("dialog").close();
};
async function boot() {
  try {
    const info = await (await fetch("/healthz")).json();
    if (info.failed) {
      failure("Model failed to load. Reopen the fully extracted app.");
      status("Detector unavailable");
      return;
    }
    if (!info.ready) {
      setTimeout(boot, 400);
      return;
    }
    ready = true;
    $("start").disabled = false;
    search();
  } catch {
    status("Waiting for computer…");
    setTimeout(boot, 1500);
  }
}
listCameras();
fit();
boot();
