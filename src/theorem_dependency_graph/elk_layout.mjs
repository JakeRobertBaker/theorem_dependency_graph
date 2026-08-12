import { pathToFileURL } from "node:url";

if (!process.argv[2]) {
  throw new Error("expected the path to elk.bundled.js as the first argument");
}

const { default: ELK } = await import(pathToFileURL(process.argv[2]).href);

let input = "";
for await (const chunk of process.stdin) {
  input += chunk;
}

const graph = JSON.parse(input);
const elk = new ELK();
const result = await elk.layout(graph);
process.stdout.write(JSON.stringify(result));
