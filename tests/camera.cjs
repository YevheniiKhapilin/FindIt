// Run from the repository root with Chrome and playwright-core installed.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { createInterface } = require("node:readline");

async function test(b, url) {
  const p = await b.newPage({ viewport: { width: 1300, height: 855 } });
  const errors = [];
  p.on("pageerror", (err) => errors.push(err.message));

  await p.addInitScript(() => {
    // Feed a known 30 Hz scene through a real MediaStreamTrack.
    navigator.mediaDevices.getUserMedia = async () => {
      const view = document.createElement("canvas");
      view.width = 640;
      view.height = 480;
      const context = view.getContext("2d");
      const stream = view.captureStream(30);
      const interval = setInterval(() => {
        if (!stream.active) {
          clearInterval(interval);
          return;
        }
        context.fillStyle = "white";
        context.fillRect(0, 0, 640, 480);
        if (window.testPhoto) {
          const pic = window.testPhoto;
          const scale = Math.min(640 / pic.width, 480 / pic.height);
          context.drawImage(
            pic,
            (640 - pic.width * scale) / 2,
            (480 - pic.height * scale) / 2,
            pic.width * scale,
            pic.height * scale,
          );
          return;
        }
        context.fillStyle = "blue";
        context.fillRect(120, 120, 160, 160);
      }, 1000 / 30);
      return stream;
    };
  });
  await p.goto(url);
  await p.waitForSelector(".box");
  for (const code of [
    "NotAllowedError",
    "NotFoundError",
    "NotReadableError",
    "OverconstrainedError",
  ]) {
    const denied = await b.newPage();
    await denied.addInitScript((name) => {
      navigator.mediaDevices.getUserMedia = () =>
        Promise.reject(new DOMException("test", name));
    }, code);
    await denied.goto(url);
    await denied.click("#start");
    await denied.waitForSelector("#notice");
    assert(await denied.locator("#start").isEnabled());
    assert(await denied.locator("#video").isHidden());
    await denied.close();
  }
  for (const width of [320, 390, 768, 820, 830, 1024, 1102, 1450]) {
    await p.setViewportSize({ width, height: 840 });
    await p.waitForTimeout(100);
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      "overflow at " + width,
    );
  }
  await p.setViewportSize({ width: 1280, height: 855 });
  for (const n of [2, 0, 1, 2, 1, 0])
    await p.locator("#samples button").nth(n).click();
  await p.waitForSelector('.box:has-text("Headphones")');
  console.log("Rapid switching OK");
  await p.fill("#label", "blue square");
  await p.evaluate(() => {
    window.original = navigator.mediaDevices.getUserMedia.bind(
      navigator.mediaDevices,
    );
    navigator.mediaDevices.getUserMedia = async (c) => {
      window.pending = await original(c);
      await new Promise((r) => (window.sendStream = r));
      return window.pending;
    };
  });
  await p.click("#start");
  await p.waitForFunction(() => window.sendStream);
  await p.click("#start");
  await p.evaluate(() => window.sendStream());
  await p.waitForFunction(() => pending.getTracks()[0].readyState === "ended");
  console.log("Cancelled camera released");
  await p.evaluate(() => {
    navigator.mediaDevices.getUserMedia = window.original;
  });
  const open = async () => {
    await p.click("#start");
    await p.waitForSelector("#video");
    await p.waitForSelector(".box");
  };
  await open();
  assert.deepEqual(await p.locator(".chips button").allTextContents(), [
    "Eyes",
    "Mouth",
    "Box",
    "Vehicle",
  ]);
  if (process.env.FACE_SAMPLE) {
    await p.evaluate(async (data) => {
      const photo = new Image();
      photo.src = "data:image/jpeg;base64," + data;
      await photo.decode();
      window.testPhoto = photo;
    }, require("node:fs").readFileSync(process.env.FACE_SAMPLE).toString("base64"));
    for (const [part, count] of [
      ["Eyes", 2],
      ["Mouth", 1],
    ]) {
      await p.locator(".chips button", { hasText: part }).click();
      await p.waitForFunction(
        (n) => document.querySelectorAll(".box.feature").length === n,
        count,
      );
      assert.equal(await p.locator(".box.feature span").count(), 0);
      console.log(await p.locator("#status").textContent());
    }
    await p.evaluate(() => (window.testPhoto = null));
    await p.fill("#label", "blue square");
    await p.press("#label", "Enter");
    await p.waitForSelector(".box:not(.feature)");
  }
  await p.click("summary");
  for (const value of ["416", "512", "640"]) {
    await p.selectOption("#speed", value);
    await p.waitForFunction(() =>
      document.querySelector("#fps").textContent.includes("fps"),
    );
    console.log(value, await p.locator("#fps").textContent());
    assert(await p.locator("#video").isVisible());
  }
  await p.evaluate(
    () => (window.prevStream = document.querySelector("#video").srcObject),
  );
  await p.click("#freeze");
  await p.waitForSelector("#restore");
  assert(
    await p.evaluate(
      () => window.prevStream.getTracks()[0].readyState === "ended",
    ),
  );
  console.log("Freeze released camera");
  await open();
  await p.click("#expand");
  await p.click("#exitLive");
  assert(await p.locator("#video").isHidden());
  console.log("Expanded stop OK");
  await open();
  await p.evaluate(() =>
    document
      .querySelector("#video")
      .srcObject.getVideoTracks()[0]
      .dispatchEvent(new Event("ended")),
  );
  await p.waitForSelector('#notice:has-text("disconnected")');
  console.log("Disconnected camera OK");
  await open();
  await p.evaluate(() => document.querySelector("#video").pause());
  await p.waitForSelector('#notice:has-text("stopped sending")', {
    timeout: 9500,
  });
  assert(await p.locator("#video").isHidden());
  console.log("Frozen video released");
  assert.deepEqual(errors, []);
}
async function run() {
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--use-fake-device-for-media-stream"],
  });
  const server = spawn(process.env.PYTHON || "python", ["-u", "server.py"], {
    stdio: ["ignore", "pipe", "inherit"],
  });
  try {
    const lines = createInterface({ input: server.stdout });
    for await (const line of lines) {
      if (line.startsWith("FINDIT ")) {
        return await test(browser, line.slice(7));
      }
    }
    throw Error("Server exited during startup");
  } finally {
    server.kill();
    await browser.close();
  }
}
run().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
