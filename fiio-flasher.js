"use strict";

// K11 R2R GD32 IAP. Wire layout based on kflasher and FiiO's updater.
const APP_BASE = 0x08008000;
const IMAGE_LENGTH = 193168;
const EXPECTED_SHA256 = "9b8c641450fdbd7d1fea441a65c58864115ce96657761e7293746589dd5b1b5b";
const PAGE_SIZE = 2048;
const CHUNK = 62;

function parseHex(text) {
  const bytes = new Map();
  let upper = 0, eof = false;
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    if (eof || !/^:(?:[0-9a-fA-F]{2})+$/.test(line)) throw Error("Registro HEX inválido");
    const b = Uint8Array.from(line.slice(1).match(/../g), x => parseInt(x, 16));
    if (b.length < 5 || b.length !== b[0] + 5 || b.reduce((a, x) => a + x, 0) % 256)
      throw Error("Comprimento ou checksum HEX inválido");
    const addr = b[1] * 256 + b[2], type = b[3], data = b.subarray(4, -1);
    if (type === 0) {
      for (let i = 0; i < data.length; i++) {
        const a = upper + addr + i;
        if (a < APP_BASE || a >= APP_BASE + IMAGE_LENGTH || bytes.has(a))
          throw Error("Endereço inesperado ou duplicado");
        bytes.set(a, data[i]);
      }
    } else if (type === 4 && data.length === 2 && addr === 0) {
      upper = (data[0] * 256 + data[1]) * 65536;
    } else if (type === 5 && data.length === 4 && addr === 0) {
      // Start linear address is metadata, not firmware.
    } else if (type === 1 && data.length === 0 && addr === 0) {
      eof = true;
    } else {
      throw Error("Tipo de registro HEX inesperado");
    }
  }
  if (!eof || bytes.size !== IMAGE_LENGTH) throw Error("Imagem incompleta");
  const image = new Uint8Array(IMAGE_LENGTH);
  for (let i = 0; i < image.length; i++) {
    if (!bytes.has(APP_BASE + i)) throw Error("Lacuna na imagem");
    image[i] = bytes.get(APP_BASE + i);
  }
  const vector = new DataView(image.buffer);
  if (vector.getUint32(0, true) !== 0x2000b410 || vector.getUint32(4, true) !== 0x080081e1)
    throw Error("Vetores inesperados");
  return image;
}

function frame(command, payload = new Uint8Array()) {
  if (payload.length > CHUNK) throw Error("Payload longo demais");
  const result = new Uint8Array(63);
  result[0] = command;
  result.set(payload, 1);
  return result;
}

function erasePayload(length) {
  if (length !== IMAGE_LENGTH) throw Error("Tamanho inesperado");
  const result = new Uint8Array(9), dv = new DataView(result.buffer);
  dv.setUint32(0, APP_BASE, true);
  result[4] = Math.ceil(length / PAGE_SIZE);
  dv.setUint32(5, length, true);
  return result;
}

if (typeof module !== "undefined") module.exports = {parseHex, frame, erasePayload, APP_BASE, IMAGE_LENGTH, EXPECTED_SHA256};

if (typeof document !== "undefined") {
  const $ = id => document.getElementById(id);
  let device, image, pending;
  function log(text) { $("log").textContent += text + "\n"; }
  function receive(timeout) {
    if (pending) throw Error("Já existe uma resposta pendente");
    let timer;
    const promise = new Promise((resolve, reject) => {
      timer = setTimeout(() => { pending = null; reject(Error("Tempo esgotado esperando resposta")); }, timeout);
      pending = data => { clearTimeout(timer); pending = null; resolve(data); };
    });
    return {promise, cancel() { clearTimeout(timer); pending = null; }};
  }
  async function request(command, payload, timeout) {
    const r = receive(timeout);
    try { await device.sendReport(1, frame(command, payload)); return await r.promise; }
    catch (e) { r.cancel(); throw e; }
  }
  function input(e) {
    if (e.reportId !== 2) return;
    const data = new Uint8Array(e.data.buffer, e.data.byteOffset, e.data.byteLength).slice();
    if (pending) pending(data);
    else log("Resposta inesperada: " + Array.from(data.slice(0, 4), x => x.toString(16).padStart(2, "0")).join(" "));
  }
  $("connect").onclick = async () => {
    try {
      const devices = await navigator.hid.requestDevice({filters: [{vendorId: 0x28e9, productId: 0x028b}]});
      if (devices.length !== 1) throw Error("Selecione um único GD32 IAP");
      device = devices[0];
      await device.open();
      device.addEventListener("inputreport", input);
      const reply = await request(5, new Uint8Array(), 4000);
      if (reply.length < 4 || new DataView(reply.buffer, reply.byteOffset, reply.byteLength).getUint32(0, true) !== APP_BASE)
        throw Error("Endereço retornado pelo bootloader não confere");
      log("Conectado: 28e9:028b; endereço mínimo 0x08008000.");
      $("file").disabled = false;
    } catch (e) { log("Erro de conexão: " + e.message); }
  };
  $("file").onchange = async e => {
    image = null; $("flash").disabled = true;
    try {
      const file = e.target.files[0];
      const raw = await file.arrayBuffer();
      const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", raw)), b => b.toString(16).padStart(2, "0")).join("");
      if (digest !== EXPECTED_SHA256) throw Error("SHA-256 não corresponde ao diagnóstico autorizado");
      image = parseHex(new TextDecoder("utf-8", {fatal:true}).decode(raw));
      log("HEX validado: " + digest + "; 193168 bytes, 95 páginas.");
      $("flash").disabled = false;
    } catch (err) { log("Imagem rejeitada: " + err.message); }
  };
  $("flash").onclick = async () => {
    if (!device || !image || !confirm("Apagar 95 páginas e gravar o firmware diagnóstico autorizado? Não desconecte o aparelho.")) return;
    $("connect").disabled = $("file").disabled = $("flash").disabled = true;
    let eraseStarted = false;
    try {
      // Recheck immediately before erase.
      const info = await request(5, new Uint8Array(), 4000);
      if (info.length < 4 || new DataView(info.buffer, info.byteOffset, info.byteLength).getUint32(0, true) !== APP_BASE)
        throw Error("Endereço mínimo mudou");
      eraseStarted = true;
      log("Enviando apagamento; não desconecte.");
      const ack = await request(2, erasePayload(image.length), 15000);
      if (!ack.length || ack[0] !== 1) throw Error("ACK de apagamento inesperado");
      log("Apagamento: ACK 02 01. Enviando imagem...");
      // Arm before the final write, so a fast device cannot race the listener.
      let final;
      for (let offset = 0; offset < image.length; offset += CHUNK) {
        const last = offset + CHUNK >= image.length;
        if (last) final = receive(30000);
        try { await device.sendReport(1, frame(3, image.subarray(offset, offset + CHUNK))); }
        catch (e) { if (final) final.cancel(); throw e; }
        if ((offset / CHUNK) % 256 === 0) log("Enviados " + offset + " / " + image.length + " bytes");
      }
      const done = await final.promise;
      if (!done.length || done[0] !== 2) throw Error("Status final inesperado");
      log("ACK final 02 02 recebido. Não houve leitura independente da flash. Saia por RETURN no aparelho.");
    } catch (err) {
      log("ERRO: " + err.message + (eraseStarted ? ". A flash pode estar incompleta; mantenha energia e não saia de UPDATE." : ". Nenhum apagamento foi solicitado."));
    }
  };
}
