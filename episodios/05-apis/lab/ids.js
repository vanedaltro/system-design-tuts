// Node.js; compara precisão de IDs, sem instalar bibliotecas.
const assert = require("node:assert/strict");

const numeros = JSON.parse('[9007199254740992,9007199254740993]');
const strings = JSON.parse('["9007199254740992","9007199254740993"]');

assert.equal(numeros[0], numeros[1]);
assert.notEqual(strings[0], strings[1]);
assert.equal(BigInt(strings[1]) - BigInt(strings[0]), 1n);

console.log("Como números:", numeros.join(" e "));
console.log("Como strings:", strings.join(" e "));
