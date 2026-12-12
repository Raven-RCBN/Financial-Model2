// Read-only financial report tests against an isolated copy of the seeded database.
// All browser network traffic is intercepted; no production requests or writes.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { execFileSync } from "node:child_process";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || "playwright");
const directory = await fs.mkdtemp(path.join(os.tmpdir(), "fm2-excel-test-"));
await fs.copyFile(process.env.FM2_TEST_DB_PATH || "data/plantation-financial-model.db.json", path.join(directory, "db.json"));
const base = "http://127.0.0.1:43193", origin = "https://fm2.digitalpalm.ai";
const child = spawn(process.execPath, ["server.mjs"], {
  env: { ...process.env, PORT: "43193", FM2_DB_PATH: path.join(directory, "db.json"),
    FM2_ADMIN_USER: "admin-test", FM2_ADMIN_PASSWORD: "Synthetic-Calculation-Test-Only", FM2_AUTH_USER: "finance-test",
    FM2_AUTH_PASSWORD: "Synthetic-Excel-Test-Only", FM2_AUDIT_FREEZE: "0", FM2_MONGODB_URI: "", MONGODB_URI: "" },
  stdio: ["ignore", "pipe", "pipe"],
});
let browser;
try {
  await new Promise((resolve, reject) => {
    child.stdout.on("data", data => { if (String(data).includes("running at")) resolve(); });
    child.on("exit", code => reject(new Error(`Server exited ${code}`)));
    setTimeout(() => reject(new Error("Startup timeout")), 10000).unref();
  });
  browser = await chromium.launch({ channel: "chrome", headless: true });
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
  const login = await fetch(base + "/login", { method: "POST", redirect: "manual",
    body: new URLSearchParams({ userid: "finance-test", password: "Synthetic-Excel-Test-Only" }) });
  assert.equal(login.status, 303);
  const cookie = login.headers.get("set-cookie").split(";")[0];
  await context.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) return route.abort();
    if (url.pathname.includes("cpo-market") || url.pathname.endsWith("/market-ticker")) {
      return route.fulfill({ status: 503, contentType: "application/json", body: "{}" });
    }
    const response = await route.fetch({ url: base + url.pathname + url.search,
      headers: { ...route.request().headers(), cookie }, maxRedirects: 0 });
    await route.fulfill({ response });
  });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("dialog", async dialog => { errors.push(dialog.message()); await dialog.dismiss(); });
  await page.goto(origin + "/app");
  await page.waitForSelector(".report-card", { state: "attached" });
  await page.locator('[data-view="dashboards"]').click();

  async function download(button = "#downloadReport") {
    const pending = page.waitForEvent("download", { timeout: 20000 }).catch(error => error);
    await page.locator(button).click();
    const item = await pending;
    if (item instanceof Error) throw new Error(errors.join("; ") || `${item.message}; button: ${await page.locator(button).textContent()}`);
    assert.ok(item.suggestedFilename().endsWith(".xlsx"));
    const destination = path.join(directory, item.suggestedFilename());
    await item.saveAs(destination);
    const bytes = await fs.readFile(destination);
    assert.equal(bytes.subarray(0, 2).toString(), "PK", "Must be a real zipped XLSX, not CSV/HTML renamed");
    await page.waitForFunction(() => !document.querySelector("#downloadReport").disabled);
    return { destination, bytes };
  }

  if (process.env.FM2_TEST_DB_PATH) {
    await page.locator('[data-report="Summary (US$)"]').click();
    const report = page.locator("#reportDetail .report-output");
    assert.equal(await report.getByText("106,000,000", { exact: true }).count() > 0, true);
    assert.equal(await report.getByText("21.88%", { exact: true }).count() > 0, true);
    assert.deepEqual(await page.locator("#downloadAllReports").evaluate(button => ({
      hidden: button.hidden, bound: typeof button.onclick, export: typeof window.FM2ReportExcel?.createWorkbookGrids,
    })), { hidden: false, bound: "function", export: "function" });
    const combined = await download("#downloadAllReports");
    const { bytes } = await download();
    const checks = process.env.FM2_REV4_TEMPLATE_PATH ? null : await page.evaluate(async bytes => {
      const workbook = new ExcelJS.Workbook();
      await workbook.xlsx.load(new Uint8Array(bytes));
      const result = {};
      workbook.worksheets[0].eachRow(row => row.eachCell(cell => {
        if (cell.value === 106000000) result.debt = true;
        if (typeof cell.value === "number" && Math.abs(cell.value - 0.2188399741763427) < 1e-12) result.irr = cell.numFmt;
        if (cell.value instanceof Date && cell.value.toISOString().startsWith("2026-07-01")) result.date = cell.numFmt;
      }));
      return result;
    }, [...bytes]);
    if (checks) assert.deepEqual(checks, { debt: true, irr: "0.00%", date: "yyyy" });
    const db = JSON.parse(await fs.readFile(process.env.FM2_TEST_DB_PATH, "utf8"));
    assert.equal(db.reportTables.length, 27);
    const combinedNames = process.env.FM2_REV4_TEMPLATE_PATH ? null : await page.evaluate(async bytes => {
      const workbook = new ExcelJS.Workbook();
      await workbook.xlsx.load(new Uint8Array(bytes));
      return workbook.worksheets.map(sheet => sheet.name);
    }, [...combined.bytes]);
    if (combinedNames) {
      assert.equal(combinedNames.length, 27);
      assert.deepEqual([...combinedNames].sort(), db.reportTables.map(t => t.sheetName).sort());
    } else {
      execFileSync(process.env.PYTHON || "python3", ["tests/compare_rev4_workbooks.py",
        process.env.FM2_REV4_TEMPLATE_PATH, combined.destination], { stdio: "inherit" });
    }
    console.log("PASS: combined 27-tab Rev4 Excel download.");
    for (const table of db.reportTables) {
      await page.locator("[data-report]").and(page.getByRole("button", { name: table.sheetName, exact: false }))
        .evaluateAll((nodes, name) => nodes.find(node => node.dataset.report === name).click(), table.sheetName);
      const file = await download();
      if (process.env.FM2_REV4_TEMPLATE_PATH) {
        execFileSync(process.env.PYTHON || "python3", ["tests/compare_rev4_workbooks.py",
          process.env.FM2_REV4_TEMPLATE_PATH, file.destination, table.sheetName], { stdio: "inherit" });
        console.log(`PASS: ${table.sheetName}`);
        continue;
      }
      const faults = await page.evaluate(async ({ table, bytes }) => {
        const workbook = new ExcelJS.Workbook();
        await workbook.xlsx.load(new Uint8Array(bytes));
        const sheet = workbook.getWorksheet(table.sheetName);
        const grid = document.querySelector("#reportDetail .report-output table");
        const failures = [];
        for (const address of table.whiteFillCells || []) {
          if (sheet.getCell(address).fill?.fgColor?.argb !== "FFFFFFFF") failures.push([address, "peripheral white fill"]);
        }
        if (grid.rows.length !== table.rows.length) failures.push("Web row count");
        if (JSON.stringify([...sheet.model.merges].sort()) !== JSON.stringify([...table.merges].sort())) failures.push("Merged ranges");
        for (const row of table.rows) for (const source of row.cells) {
          const cell = sheet.getCell(source.address);
          if ((cell.alignment?.indent || 0) !== (source.alignment?.indent || 0)) failures.push([source.address, "indent"]);
          const underline = cell.font?.underline === true ? "single" : cell.font?.underline;
          if ((underline || null) !== (source.excelFont.underline || null)) failures.push([source.address, "underline"]);
          if (source.excelStyle?.fillColor === "#FFFFFF" && cell.fill?.fgColor?.argb !== "FFFFFFFF") failures.push([source.address, "white fill"]);
          if (source.value == null) continue;
          const value = source.timeValue != null && cell.value instanceof Date
            ? (cell.value.getTime() - Date.UTC(1899, 11, 30)) / 86400000
            : cell.value instanceof Date ? cell.value.toISOString().slice(0, 10) : cell.value;
          const format = code => (code || "General").replace(/\\([() \-])/g, "$1");
          if (value !== (source.timeValue ?? source.value) || format(cell.numFmt) !== format(source.numberFormat)) {
            failures.push([source.address, value, source.value, cell.numFmt, source.numberFormat]);
          }
          const style = source.excelStyle || {};
          if (style.fillColor && cell.fill?.fgColor?.argb !== "FF" + style.fillColor.slice(1)) failures.push([source.address, "fill"]);
          if (style.fontColor && cell.font?.color?.argb !== "FF" + style.fontColor.slice(1)) failures.push([source.address, "font colour"]);
          if (Boolean(cell.font?.bold) !== source.excelFont.bold) failures.push([source.address, "bold"]);
          if (Boolean(cell.font?.italic) !== source.excelFont.italic) failures.push([source.address, "italic"]);
          if (source.excelFont.name && cell.font?.name !== source.excelFont.name) failures.push([source.address, "font family"]);
          if (source.excelFont.size && cell.font?.size !== source.excelFont.size) failures.push([source.address, "font size"]);
          for (const axis of ["horizontal", "vertical"]) {
            if (source.alignment?.[axis] && cell.alignment?.[axis] !== source.alignment[axis]) failures.push([source.address, axis]);
          }
          if (Boolean(cell.alignment?.wrapText) !== Boolean(source.alignment?.wrapText)) failures.push([source.address, "wrap"]);
          for (const [edge, border] of Object.entries(source.border || {})) {
            if (cell.border?.[edge]?.style !== border.style) failures.push([source.address, edge]);
          }
        }
        return failures.slice(0, 10);
      }, { table, bytes: [...file.bytes] });
      assert.deepEqual(faults, [], table.sheetName);
      console.log(`PASS: ${table.sheetName}`);
    }
    assert.deepEqual(errors, []);
    console.log("PASS: Rev4 Summary report and Excel debt, IRR and date.");
    if (process.env.FM2_TEST_RECALCULATION === "1") {
      const admin = await fetch(base + "/login", { method: "POST", redirect: "manual",
        body: new URLSearchParams({ userid: "admin-test", password: "Synthetic-Calculation-Test-Only" }) });
      assert.equal(admin.status, 303);
      const response = await fetch(base + "/api/projects/" + db.projects[0].id + "/calculation-run", {
        method: "POST", headers: { cookie: admin.headers.get("set-cookie").split(";")[0] },
      });
      assert.equal(response.status, 200);
      const after = JSON.parse(await fs.readFile(path.join(directory, "db.json"), "utf8"));
      assert.deepEqual(after.transactions, db.transactions);
      const changedTargets = {
        "Year 1 Budget_OPSL": ["A1", "D3", "G3"],
        "Year 1": ["K1"], "Year 2": ["K1"], "Year 3": ["K1"],
      };
      for (const [name, addresses] of Object.entries(changedTargets)) {
        for (const address of addresses) {
          const rule = after.formulaRules.find(r => r.sheetName === name && r.cell === address);
          const source = db.reportTables.find(t => t.sheetName === name).rows.flatMap(r => r.cells).find(c => c.address === address);
          assert.equal(rule.calculationStatus, "calculated", `${name}!${address}`);
          assert.equal(rule.lastCalculatedValue, source.value, `${name}!${address}`);
        }
      }
      const changes = [];
      for (const [i, table] of db.reportTables.entries()) {
        for (const [j, row] of table.rows.entries()) {
          for (const [k, source] of row.cells.entries()) {
            if (source.value !== after.reportTables[i].rows[j].cells[k].value) changes.push(`${table.sheetName}!${source.address}`);
          }
        }
      }
      assert.equal(changes.length, 0, `FM2 recalculation changed ${changes.length} cells: ${changes.slice(0, 12).join(", ")}`);
    }
  } else {
  await page.locator('[data-report="Balance Sheet"]').click();
  const first = await download();
  // Independently compare every exported cell to the report currently on screen,
  // including raw numbers, negative display, title merges and all offscreen years.
  async function verify(bytes) {
    return page.evaluate(async bytes => {
      const workbook = new ExcelJS.Workbook();
      await workbook.xlsx.load(new Uint8Array(bytes));
      const sheet = workbook.worksheets[0];
      const root = document.querySelector("#reportDetail .report-output");
      const titles = Array.from(root.querySelectorAll(".workbook-report-title > *"), el => el.textContent.trim());
      const domRows = Array.from(root.querySelector("table").rows);
      const failures = [];
      titles.forEach((title, index) => {
        if (sheet.getCell(index + 1, 1).value !== title) failures.push(`Title ${index}`);
      });
      domRows.forEach((row, index) => {
        let column = 1;
        for (const domCell of row.cells) {
          const cell = sheet.getCell(titles.length + index + 1, column);
          const text = domCell.textContent.trim();
          if (typeof cell.value === "number") {
            const displayed = text === "-" ? 0 : Number(text.replace(/[(),]/g, "")) * (text.startsWith("(") ? -1 : 1);
            if (Math.abs(cell.value - displayed) > 0.000051) failures.push(`Number ${cell.address}: ${text}`);
          } else if ((cell.value ?? "") !== text) failures.push(`Text ${cell.address}`);
          const css = getComputedStyle(domCell);
          const rgb = css.color.match(/^rgb\((\d+), (\d+), (\d+)\)$/);
          if (rgb) {
            const expected = "FF" + rgb.slice(1).map(n => Number(n).toString(16).padStart(2, "0")).join("").toUpperCase();
            if (cell.font.color.argb !== expected) failures.push(`Colour ${cell.address}`);
          }
          column += domCell.colSpan;
        }
      });
      return { failures, rowCount: sheet.rowCount, expectedRows: titles.length + domRows.length,
        columnCount: sheet.columnCount, firstYear: sheet.getCell("D5").value, lastYear: sheet.getCell(5, sheet.columnCount).value,
        firstPeriod: sheet.getCell("D4").value, firstPeriodFormat: sheet.getCell("D4").numFmt,
        frozen: sheet.views[0], merged: sheet.getCell("B1").isMerged,
        titleFill: sheet.getCell("A1").fill.fgColor.argb,
        titleEndFill: sheet.getCell(1, sheet.columnCount).fill.fgColor.argb,
        emptyYearHeader: sheet.getCell("A5").value,
        ppe: sheet.getCell("D7").value,
        sourcePpe: state.projectData.reportTables.find(t => t.sheetName === "Balance Sheet")?.rows.find(r => r.label === "PPE")?.values[0],
      };
    }, [...bytes]);
  }
  const balance = await verify(first.bytes);
  assert.deepEqual(balance.failures, []);
  assert.equal(balance.rowCount, balance.expectedRows);
  assert.equal(balance.columnCount, 30);
  assert.equal(balance.firstYear, 2026);
  assert.equal(balance.lastYear, 2052);
  assert.equal(balance.firstPeriod, 0);
  assert.equal(balance.firstPeriodFormat, '0;(0);0');
  assert.equal(balance.ppe, Number(balance.sourcePpe));
  assert.equal(balance.merged, true);
  assert.equal(balance.titleEndFill, balance.titleFill);
  assert.equal(balance.emptyYearHeader, null);
  assert.equal(balance.frozen.xSplit, 3);
  assert.equal(balance.frozen.ySplit, 5);
  await page.screenshot({ path: path.join(directory, "balance-sheet-screen.png"), fullPage: false });
  await page.locator("#viewReport").click();
  const modal = await download("#modalDownloadReport");
  assert.deepEqual((await verify(modal.bytes)).failures, []);
  await page.locator("#closeReportModal").click();

  // Cover every report variant, including compact worksheet grids and fallback reports.
  const names = await page.locator("[data-report]").evaluateAll(nodes => nodes.map(node => node.dataset.report));
  for (const name of names.filter(name => name !== "Balance Sheet")) {
    await page.locator("[data-report]").filter({ hasText: name }).first().click();
    // Exact selection avoids overlapping names such as Year 1 and Year 1 Budget.
    await page.evaluate(name => { state.selectedReport = name; renderReports(); }, name);
    const file = await download();
    const result = await verify(file.bytes);
    assert.deepEqual(result.failures, [], name);
    assert.equal(result.rowCount, result.expectedRows, name);
  }
  // Text must stay inert, and blank/zero/negative/fractional values stay distinct.
  await page.evaluate(() => {
    state.selectedReport = "Balance Sheet";
    const table = state.projectData.reportTables.find(t => t.sheetName === "Balance Sheet");
    table.rows.push({ label: '=HYPERLINK("https://example.test","literal")', values: [0, null, -1234.56789, 0.000001, 12.5] });
    renderReports();
  });
  const edge = await download();
  const edgeResult = await page.evaluate(async bytes => {
    const wb = new ExcelJS.Workbook(); await wb.xlsx.load(new Uint8Array(bytes));
    const row = wb.worksheets[0].lastRow;
    return { label: row.getCell(1).value, zero: row.getCell(4).value, blank: row.getCell(5).value,
      negative: row.getCell(6).value, negativeFormat: row.getCell(6).numFmt,
      tiny: row.getCell(7).value, tinyFormat: row.getCell(7).numFmt };
  }, [...edge.bytes]);
  assert.equal(typeof edgeResult.label, "string");
  assert.equal(edgeResult.zero, 0);
  assert.equal(edgeResult.blank, "-");
  assert.equal(edgeResult.negative, -1234.56789);
  assert.equal(edgeResult.negativeFormat, '#,##0.0000;(#,##0.0000);"-"');
  assert.equal(edgeResult.tiny, 0.000001);
  assert.equal(edgeResult.tinyFormat, '"-"');
  assert.deepEqual(errors, []);
  await context.unrouteAll({ behavior: "wait" });
  console.log(`PASS: ${names.length} reports, main and preview XLSX downloads, values/styles/all periods, frozen headings, numeric precision and inert text.`);
  console.log(`Test downloads and screenshot: ${directory}`);
  }
} finally {
  await browser?.close();
  child.kill();
  await new Promise(resolve => child.exitCode !== null ? resolve() : child.once("exit", resolve));
  await fs.rm(path.join(directory, "db.json"), { force: true });
}
