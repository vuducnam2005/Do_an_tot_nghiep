export interface StreamEvent {
  name: string;
  data: unknown;
}

/** Turns the pieces of an event stream into whole events; a piece may end in the middle of one. */
export function createEventReader(onEvent: (event: StreamEvent) => void): (chunk: string) => void {
  let waiting = "";
  return (chunk) => {
    waiting = (waiting + chunk).replaceAll("\r\n", "\n");
    let end = waiting.indexOf("\n\n");
    while (end >= 0) {
      const block = waiting.slice(0, end);
      waiting = waiting.slice(end + 2);
      end = waiting.indexOf("\n\n");
      let name = "message";
      const data: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) name = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
      }
      // A block without data is a "still working" note
      if (data.length > 0) onEvent({ name, data: JSON.parse(data.join("\n")) as unknown });
    }
  };
}
