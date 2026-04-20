const fs = require('fs');
const path = require('path');

// JSON Streamer init fuer zu grosse JSONs
const { chain } = require('stream-chain');
const { parser } = require('stream-json');
const { streamArray } = require('stream-json/streamers/StreamArray');

const datasetPath = process.argv[2];

if (!datasetPath) {
  console.error("No dataset provided");
  process.exit(1);
}

// Output-Ordner: /dist/
const outputDir = path.join(__dirname, 'dist');
if (!fs.existsSync(outputDir)) {
  fs.mkdirSync(outputDir, { recursive: true });
}

// outputDir leeren 
fs.readdirSync(outputDir).forEach(entry => {
  const entryPath = path.join(outputDir, entry);
  fs.rmSync(entryPath, { recursive: true, force: true });
});

// HTML-Template
function createHtml(doc) {
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Document ${doc.docno}</title>
</head>
<body>
  <h1>Document ${doc.docno}</h1>
  <p>${doc.text}</p>
  <hr>
  <a href="/index.html">Back to index</a>

  <script src="/pagefind/pagefind-ui.js"></script>
</body>
</html>`;
}

let amount = 0;

const pipeline = chain([
  fs.createReadStream(datasetPath),
  parser(),
  streamArray()
]);

pipeline.on('data', ({ value }) => {
  const filePath = path.join(outputDir, `${value.docno}.html`);
  fs.writeFileSync(filePath, createHtml(value));
  amount++;
});

pipeline.on('end', () => {
  console.log(`${amount} files generated`);
});

pipeline.on('error', err => {
  console.error("Stream error:", err);
});