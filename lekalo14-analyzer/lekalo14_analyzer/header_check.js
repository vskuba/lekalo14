// The one header: the same place on every page, stays while scrolling, the picture is saved from every page. header_check.js PAGE [PICTURES]
const p = require("puppeteer-core"),
  fs = require("fs"),
  path = require("path");
const PLACES = () =>
  JSON.stringify(
    [...document.querySelectorAll(".top, .top > *")]
      .filter(e => e.offsetWidth)
      .map(e => [e.className, ...["x", "y", "width", "height"].map(side => e.getBoundingClientRect()[side])]),
  );
(async () => {
  const b = await p.launch({ executablePath: "/usr/bin/google-chrome", args: ["--no-sandbox", "--disable-dev-shm-usage"] });
  const q = await b.newPage(),
    bad = [],
    sizes = [],
    wait = n => new Promise(r => setTimeout(r, n));
  q.on("pageerror", e => bad.push(e.message));
  // the picture is caught at the link that saves it: nothing is written to the disk by the browser
  await q.evaluateOnNewDocument(() => {
    HTMLAnchorElement.prototype.click = function () {
      window.saved = this.href;
    };
  });
  await q.setViewport({ width: 1500, height: 800 });
  await q.goto("file://" + path.resolve(process.argv[2]));
  // one page of every kind: the whole menu holds hundreds of the same ones
  const pages = await q.evaluate(() => {
    const kinds = {};
    for (const a of document.querySelectorAll("#menu a")) kinds[a.hash.split("/")[1]] ??= a.hash;
    return Object.values(kinds);
  });
  let first;
  for (const [i, page] of pages.entries()) {
    await q.evaluate(hash => (location.hash = hash), page);
    await wait(page.includes("analyzer") ? 2500 : 300);
    const now = await q.evaluate(PLACES);
    first ??= now;
    if (now != first) bad.push(page + " has another header " + now);
    const words = await q.$eval(".top", e => e.innerText);
    if (words.includes("[object")) bad.push(page + " header says " + words);
    if (await q.evaluate(() => document.querySelectorAll("main .theme, main .png, main .bar").length))
      bad.push(page + " has its own buttons");
    await q.evaluate(() => (window.saved = ""));
    await q.click(".top .png");
    const saved = await q
      .waitForFunction(() => window.saved, { timeout: 6000 })
      .then(
        h => h.jsonValue(),
        () => "",
      );
    if (!saved.startsWith("data:image/png"))
      bad.push(page + " saves no picture: " + (await q.$eval(".top .png", e => e.textContent)));
    sizes.push(saved.length);
    const colours = await q.evaluate(async source => {
      const image = new Image();
      image.src = source;
      if (!(await image.decode().then(() => true, () => false))) return 0;
      const c = document.createElement("canvas"),
        x = c.getContext("2d");
      c.width = c.height = 300;
      x.drawImage(image, 0, 0, 300, 300);
      return new Set(new Uint32Array(x.getImageData(0, 0, 300, 300).data.buffer)).size;
    }, saved);
    if (colours < 20) bad.push(`${page} saves an empty picture, ${colours} colours`);
    if (process.argv[3] && saved)
      fs.writeFileSync(process.argv[3] + "png" + i + ".png", Buffer.from(saved.split(",")[1], "base64"));
    await wait(1900);
    await q.evaluate(() => scrollTo(0, 700));
    await wait(150);
    if ((await q.evaluate(PLACES)) != first) bad.push(page + " header moves on scroll");
    if (process.argv[3]) await q.screenshot({ path: process.argv[3] + i + ".png" });
  }
  console.log(bad.length ? "BAD\n" + bad.join("\n") : `OK ${pages.join(" ")}, pictures ${sizes.join(" ")}`);
  await b.close();
})();
