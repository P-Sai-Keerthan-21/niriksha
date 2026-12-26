// Text recognition as in backend/app/ocr/service.py, for one invented statement of two pages. SYNTHETIC.
import { deflateSync, crc32 } from "node:zlib";

const ROWS = [
  [["SYNTHETIC DATA, NOT A REAL RECORD", 99.1]], [["Account Number: 000555666777", 99.2]],
  [["Date", 99.8], ["Narration", 99.7], ["Reference", 99.8], ["Debit", 99.8], ["Credit", 99.4], ["Balance", 99.6]],
  [["12/03/2026", 99.8], ["IMPS IN", 97.1], ["SYNREF0003", 99.5], ["30,000.00", 99.7], ["31,200.00", 99.7]],
  [["12/03/2026", 99.6], ["ATM 1CASH", 94], ["SYNRER F2001", 94.8], ["20,000.00", 99.8], ["11,200.00", 99.1]],
];
const pages = new Map();

/** A white page with grey bars: enough to see where the picture stands. */
function picture() {
  const [width, height] = [600, 800];
  const rows = Buffer.alloc((width + 1) * height, 255);
  for (let y = 0; y < height; y += 1) {
    rows[y * (width + 1)] = 0;
    if (y > 60 && y < 420 && y % 60 < 14) rows.fill(120, y * (width + 1) + 50, y * (width + 1) + 50 + 380 - (y % 7) * 10);
  }
  const chunk = (name, body) => {
    const part = Buffer.concat([Buffer.from(name), body]);
    const [size, sum] = [Buffer.alloc(4), Buffer.alloc(4)];
    size.writeUInt32BE(body.length);
    sum.writeUInt32BE(crc32(part));
    return Buffer.concat([size, part, sum]);
  };
  const head = Buffer.alloc(13);
  head.writeUInt32BE(width, 0);
  head.writeUInt32BE(height, 4);
  head.set([8, 0, 0, 0, 0], 8);
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", head), chunk("IDAT", deflateSync(rows)), chunk("IEND", Buffer.alloc(0))]).toString("base64");
}

function view(file) {
  const list = pages.get(file.id) ?? [];
  return {
    label: "processed extract (OCR)", engine: "RAPIDOCR_1_4_4_PPOCR_V4", page_count: list.length ? 2 : null, pages: list,
    finished: list.length === 2 && list.every((one) => one.reviewed_at || !one.needs_review), editable: file.processing_status === "NEEDS_OCR",
  };
}

export async function ocrRoute(method, action, file, { page, body, run, limit, name, conflict }) {
  if (action === "/picture") return [200, { png_base64: picture() }];
  if (action === "/stop") return [204];
  if (method === "GET") return [200, view(file)];
  if (file.processing_status !== "NEEDS_OCR") throw conflict("this file does not wait for text recognition");
  if (action === "") {
    await run([{ step: "CHECKING_FILE" }, { step: "READING_PAGES", done: 0, total: 2 }, { step: "READING_PAGES", done: 1, total: 2 }]);
    const failed = process.env.TN_MOCK_OCR_FAIL === "1";
    pages.set(file.id, [1, 2].map((number) => {
      if (failed && number === 2) {
        return {
          page: 2, status: "FAILED", confidence: null, threshold: limit, needs_review: true, reviewed_at: null, reviewed_by_name: null, doubtful: 0, pieces: [],
        };
      }
      const rows = number === 1 ? ROWS : ROWS.slice(0, 4);
      const pieces = rows.flatMap((row, line) => row.map(([text, confidence], index) =>
        ({ line: line + 1, left: 30 + index * 90, right: 100 + index * 90, text, confidence, corrected: false, read_as: null })));
      const doubtful = pieces.filter((one) => one.confidence < limit).length;
      return {
        page: number, status: "READ", confidence: 98.9, threshold: limit, needs_review: doubtful > 0, reviewed_at: null, reviewed_by_name: null, doubtful, pieces,
      };
    }));
  } else {
    const own = pages.get(file.id)?.find((one) => one.page === page);
    if (!own) throw conflict("this text is not on the page");
    if (own.reviewed_at) throw conflict("this page was already compared");
    if ((body.leave_out ?? false) !== (own.status === "FAILED")) throw conflict("only a page that could not be read can be left out");
    for (const { piece, text } of body.corrections ?? []) {
      Object.assign(own.pieces[piece], { read_as: own.pieces[piece].text, text, corrected: true });
    }
    Object.assign(own, { needs_review: own.status === "FAILED", doubtful: 0, reviewed_at: new Date().toISOString(), reviewed_by_name: name });
  }
  if (view(file).finished) file.processing_status = "REGISTERED";
  return [200, view(file)];
}
