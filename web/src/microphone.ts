import { t } from "./i18n";

const RATE = 16_000; // expected by the speech models

export interface Recording {
  /** Stop and get the sound, as a WAV file with one channel. */
  finish: () => Promise<Blob>;
  cancel: () => void;
}

/** Record the microphone. `onLevel` receives the loudness, between 0 and 1, about 20 times a second. */
export async function record(onLevel: (level: number) => void): Promise<Recording> {
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
  } catch (e) {
    const name = e instanceof DOMException ? e.name : "";
    throw new Error(
      name === "NotFoundError"
        ? t("No microphone was found.")
        : name === "NotAllowedError"
          ? t("The microphone is refused. Allow it for this page, then try again.")
          : t("The microphone cannot be used."),
    );
  }
  const context = new AudioContext();
  const blocks: Float32Array<ArrayBuffer>[] = [];
  const close = () => {
    stream.getTracks().forEach((track) => track.stop());
    if (context.state !== "closed") void context.close();
  };
  try {
    await context.audioWorklet.addModule("/recorder.js");
  } catch (e) {
    close();
    throw e;
  }
  const node = new AudioWorkletNode(context, "recorder", { numberOfOutputs: 0 });
  node.port.onmessage = ({ data }: MessageEvent<Float32Array<ArrayBuffer>>) => {
    blocks.push(data);
    const power = data.reduce((sum, v) => sum + v * v, 0) / data.length;
    onLevel(Math.min(1, Math.sqrt(power) * 6));
  };
  context.createMediaStreamSource(stream).connect(node);
  return {
    cancel: close,
    finish: async () => {
      const rate = context.sampleRate;
      close();
      return wav(await resample(blocks, rate));
    },
  };
}

async function resample(blocks: Float32Array<ArrayBuffer>[], rate: number) {
  const length = blocks.reduce((sum, b) => sum + b.length, 0);
  if (length === 0) return new Float32Array();
  const offline = new OfflineAudioContext(1, Math.ceil((length * RATE) / rate), RATE);
  const buffer = offline.createBuffer(1, length, rate);
  let start = 0;
  for (const block of blocks) {
    buffer.copyToChannel(block, 0, start);
    start += block.length;
  }
  const source = offline.createBufferSource();
  source.buffer = buffer;
  source.connect(offline.destination);
  source.start();
  return (await offline.startRendering()).getChannelData(0);
}

/** WAV file, 16 bits per sample. */
function wav(samples: Float32Array) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const write = (at: number, text: string) =>
    [...text].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  write(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  write(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // one channel
  view.setUint32(24, RATE, true);
  view.setUint32(28, RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  write(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((v, i) =>
    view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 32767, true),
  );
  return new Blob([view.buffer], { type: "audio/wav" });
}
