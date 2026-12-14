import React from "react";

interface RichAnswerProps {
  text: string;
  activeCiteKey: string | null;
  onSelectCite: (citeKey: string) => void;
}

function renderInline(
  line: string,
  activeCiteKey: string | null,
  onSelectCite: (citeKey: string) => void
): React.ReactNode[] {
  // Split on **[C1]** or [C1] or **bold**
  const parts = line.split(/(\*\*\[C\d+\]\*\*|\[C\d+\]|\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    const citeMatch = part.match(/^(?:\*\*)?\[(C\d+)\](?:\*\*)?$/);
    if (citeMatch) {
      const key = citeMatch[1];
      return (
        <button
          key={idx}
          type="button"
          className={`cite-btn ${activeCiteKey === key ? "active" : ""}`}
          onClick={() => onSelectCite(key)}
          title={`Inspect source ${key}`}
        >
          {key}
        </button>
      );
    }
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export const RichAnswer: React.FC<RichAnswerProps> = ({
  text,
  activeCiteKey,
  onSelectCite,
}) => {
  const lines = text.split(/\r?\n/);
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];

  const flushList = (keyPrefix: number) => {
    if (listItems.length === 0) return;
    blocks.push(
      <ul key={`ul-${keyPrefix}`}>
        {listItems.map((item, i) => (
          <li key={i}>{renderInline(item, activeCiteKey, onSelectCite)}</li>
        ))}
      </ul>
    );
    listItems = [];
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushList(idx);
      return;
    }
    if (line.startsWith("### ")) {
      flushList(idx);
      blocks.push(
        <h3 key={`h3-${idx}`}>
          {renderInline(line.slice(4), activeCiteKey, onSelectCite)}
        </h3>
      );
      return;
    }
    if (line.startsWith("- ")) {
      listItems.push(line.slice(2));
      return;
    }
    flushList(idx);
    blocks.push(
      <p key={`p-${idx}`}>{renderInline(line, activeCiteKey, onSelectCite)}</p>
    );
  });
  flushList(lines.length);

  return <div className="rich-answer">{blocks}</div>;
};
