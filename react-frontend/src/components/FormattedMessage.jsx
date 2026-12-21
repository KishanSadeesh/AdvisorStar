function renderInlineBold(text) {
  const parts = String(text).split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? (
      <strong key={i} className="fmt-strong">
        {part.slice(2, -2)}
      </strong>
    ) : (
      part
    )
  );
}

function isTableRow(line) {
  const trimmed = line.trim();
  return trimmed.includes("|") && trimmed.split("|").filter((c) => c.trim().length > 0).length >= 2 && trimmed.startsWith("|");
}

function isSeparatorRow(line) {
  const trimmed = line.trim();
  if (!trimmed.includes("|") || !trimmed.includes("-")) return false;
  const cells = splitTableRow(trimmed);
  return cells.length >= 2 && cells.every((cell) => /^:?-{2,}:?$/.test(cell.replace(/\s+/g, "")));
}

function splitTableRow(line) {
  let trimmed = line.trim();
  if (trimmed.startsWith("|")) trimmed = trimmed.slice(1);
  if (trimmed.endsWith("|")) trimmed = trimmed.slice(0, -1);
  return trimmed.split("|").map((cell) => cell.trim());
}

function parseAlignments(separatorLine) {
  return splitTableRow(separatorLine).map((cell) => {
    const c = cell.replace(/\s+/g, "");
    if (c.startsWith(":") && c.endsWith(":")) return "center";
    if (c.endsWith(":")) return "right";
    return "left";
  });
}

function findNextNonEmpty(lines, startIdx) {
  let j = startIdx;
  while (j < lines.length && !lines[j].trim()) {
    j += 1;
  }
  return j;
}

export default function FormattedMessage({ text }) {
  const lines = String(text || "").split("\n");
  const blocks = [];
  let listItems = [];
  let listType = null;

  const flushList = (keyPrefix) => {
    if (listItems.length === 0) return;
    if (listType === "ol") {
      blocks.push(
        <ol key={`${keyPrefix}-ol`} className="fmt-list fmt-ol">
          {listItems.map((item, idx) => (
            <li key={idx}>{renderInlineBold(item)}</li>
          ))}
        </ol>
      );
    } else {
      blocks.push(
        <ul key={`${keyPrefix}-ul`} className="fmt-list fmt-ul">
          {listItems.map((item, idx) => (
            <li key={idx}>{renderInlineBold(item)}</li>
          ))}
        </ul>
      );
    }
    listItems = [];
    listType = null;
  };

  let idx = 0;
  while (idx < lines.length) {
    const rawLine = lines[idx];
    const trimmed = rawLine.trim();

    if (!trimmed) {
      flushList(`empty-${idx}`);
      idx += 1;
      continue;
    }

    // Markdown table detection (tolerates blank lines between rows from LLM output)
    if (isTableRow(trimmed)) {
      const sepIdx = findNextNonEmpty(lines, idx + 1);
      if (sepIdx < lines.length && isSeparatorRow(lines[sepIdx])) {
        flushList(`tbl-${idx}`);
        const headers = splitTableRow(trimmed);
        const alignments = parseAlignments(lines[sepIdx]);
        const colCount = headers.length;
        const rows = [];

        let cursor = findNextNonEmpty(lines, sepIdx + 1);
        while (cursor < lines.length && isTableRow(lines[cursor])) {
          if (!isSeparatorRow(lines[cursor])) {
            const cells = splitTableRow(lines[cursor]);
            const normalized = Array.from({ length: colCount }, (_, cIdx) => cells[cIdx] ?? "");
            rows.push(normalized);
          }
          cursor = findNextNonEmpty(lines, cursor + 1);
        }

        blocks.push(
          <div key={`table-${idx}`} className="fmt-table-wrap">
            <table className="fmt-table">
              <thead>
                <tr>
                  {headers.map((header, hIdx) => (
                    <th
                      key={hIdx}
                      style={{ textAlign: alignments[hIdx] || "left" }}
                    >
                      {renderInlineBold(header)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, rIdx) => (
                  <tr key={rIdx}>
                    {row.map((cell, cIdx) => (
                      <td
                        key={cIdx}
                        className={cIdx === 0 ? "fmt-table-key" : undefined}
                        style={{ textAlign: alignments[cIdx] || "left" }}
                      >
                        {renderInlineBold(cell)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );

        idx = cursor;
        continue;
      }
    }

    if (trimmed.startsWith("### ")) {
      flushList(`h3-${idx}`);
      blocks.push(
        <h4 key={idx} className="fmt-heading">
          {renderInlineBold(trimmed.slice(4))}
        </h4>
      );
      idx += 1;
      continue;
    }

    if (trimmed.startsWith("## ")) {
      flushList(`h2-${idx}`);
      blocks.push(
        <h3 key={idx} className="fmt-heading fmt-heading-lg">
          {renderInlineBold(trimmed.slice(3))}
        </h3>
      );
      idx += 1;
      continue;
    }

    if (/^[-•*]\s+/.test(trimmed)) {
      if (listType === "ol") flushList(`switch-ul-${idx}`);
      listType = "ul";
      listItems.push(trimmed.replace(/^[-•*]\s+/, ""));
      idx += 1;
      continue;
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      if (listType === "ul") flushList(`switch-ol-${idx}`);
      listType = "ol";
      listItems.push(trimmed.replace(/^\d+\.\s+/, ""));
      idx += 1;
      continue;
    }

    flushList(`p-${idx}`);
    blocks.push(
      <p key={idx} className="fmt-paragraph">
        {renderInlineBold(trimmed)}
      </p>
    );
    idx += 1;
  }

  flushList("end");

  return <div className="fmt-body">{blocks}</div>;
}
