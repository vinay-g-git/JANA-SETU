const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync("web/app.js", "utf8");
const speechCode = source.slice(source.indexOf("const SpeechRecognition ="), source.indexOf('$("report-form").addEventListener'));
const nodes = {
  voice: { addEventListener(_name, fn) { this.click = fn; } },
  "voice-status": {},
  language: { value: "kn" },
  text: { value: "" },
};
let recognition;
class FakeRecognition {
  constructor() { recognition = this; }
  start() {}
  stop() { this.onend(); }
}
vm.runInNewContext(speechCode, {
  window: { SpeechRecognition: FakeRecognition },
  $: id => nodes[id],
  Map,
});

nodes.voice.click();
assert.equal(recognition.lang, "kn-IN");
const result = text => Object.assign([{ transcript: text }], { isFinal: true });
recognition.onresult({ resultIndex: 0, results: [result("ಮೊದಲ ಮಾತು")] });
recognition.onresult({ resultIndex: 0, results: [result("ಮೊದಲ ಮಾತು"), result("ಎರಡನೇ ಮಾತು")] });
assert.equal(nodes.text.value, "");
recognition.onend();
assert.equal(nodes.text.value, "ಮೊದಲ ಮಾತು ಎರಡನೇ ಮಾತು");
nodes.language.value = "hi";
nodes.voice.click();
assert.equal(recognition.lang, "hi-IN");
recognition.onresult({ resultIndex: 0, results: [result("नमस्ते")] });
recognition.onend();
assert.equal(nodes.text.value, "ಮೊದಲ ಮಾತು ಎರಡನೇ ಮಾತು नमस्ते");
console.log("Voice language selection, delayed insertion and duplicate handling passed.");
