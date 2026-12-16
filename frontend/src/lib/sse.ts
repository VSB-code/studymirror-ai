export interface SSEEvent {
  event: string;
  data: string;
}

/**
 * Parses SSE event blocks from streaming chunks.
 * Handles \r\n, multiline data: fields, comments, and trailing buffers.
 */
export function parseSSEBlocks(
  chunkText: string,
  carry: string
): {
  events: SSEEvent[];
  remainder: string;
} {
  const combined = (carry + chunkText).replace(/\r\n/g, "\n");
  const blocks = combined.split("\n\n");
  const remainder = blocks.pop() ?? "";
  const events: SSEEvent[] = [];

  for (const block of blocks) {
    if (!block.trim()) continue;
    let event = "message";
    const dataLines: string[] = [];

    for (const line of block.split("\n")) {
      if (line.startsWith(":")) continue; // SSE comment
      if (line.startsWith("event:")) {
        event = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }

    if (dataLines.length > 0) {
      events.push({ event, data: dataLines.join("\n") });
    }
  }

  return { events, remainder };
}
