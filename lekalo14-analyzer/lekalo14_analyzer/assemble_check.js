// The button Assemble: copies the command, says so, closes on Esc and outside, the slider keeps its place. assemble_check.js PAGE [PICTURE]
const p = require("puppeteer-core");
(async () => {
  const b = await p.launch({ executablePath: "/usr/bin/google-chrome", args: ["--no-sandbox", "--disable-dev-shm-usage"] });
  const q = await b.newPage(),
    bad = [];
  q.on("pageerror", e => bad.push(e.message));
  await q.setViewport({ width: 1500, height: 950 });
  const ready = () => q.waitForFunction(() => document.querySelector(".az #note").textContent.length > 9);
  await q.goto("file://" + require("path").resolve(process.argv[2]) + "#/analyzer");
  await ready();
  const command = JSON.parse(await q.$eval("#logic-data", e => e.textContent)).run;
  for (const way of ["clipboard", "old way"]) {
    await q.evaluate(way => {
      window.got = "";
      document.addEventListener("copy", () => (window.got = String(getSelection())));
      Object.defineProperty(navigator, "clipboard", {
        configurable: true,
        value: {
          writeText: async t => {
            if (way == "old way") throw 1;
            window.got = t;
          },
        },
      });
    }, way);
    await q.click(".az #assemble");
    await new Promise(r => setTimeout(r, 200));
    const seen = await q.evaluate(() => [window.got, document.querySelector(".az #run-how").innerText]);
    if (seen[0] != command) bad.push(way + " copied " + seen[0]);
    if (!seen[1].includes("The command is copied") || !seen[1].includes(command)) bad.push(way + " says " + seen[1]);
    if (process.argv[3]) await q.screenshot({ path: process.argv[3] });
    way == "clipboard" ? await q.keyboard.press("Escape") : await q.mouse.click(1000, 600);
    if (!(await q.$eval(".az #run-how", e => e.hidden))) bad.push(way + " stays open");
  }
  await q.evaluate(() => {
    const z = document.querySelector(".az #z");
    z.value = 71;
    z.dispatchEvent(new Event("input"));
  });
  await q.reload();
  await ready();
  if ((await q.$eval(".az #z", e => e.value)) != 71) bad.push("the slider moved after a reload");
  console.log(bad.length ? "BAD\n" + bad.join("\n") : "OK " + command);
  await b.close();
})();
