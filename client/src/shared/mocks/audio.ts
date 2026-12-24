const SAMPLE_RATE = 8000;
const SECONDS = 60;
const HEADER_BYTES = 44;

/** A minute of silence as an 8-bit mono WAV file, standing in for a stream. */
export function silentWav(): ArrayBuffer {
  const length = SAMPLE_RATE * SECONDS;
  const bytes = new Uint8Array(HEADER_BYTES + length).fill(128, HEADER_BYTES);
  const view = new DataView(bytes.buffer);
  const text = (offset: number, value: string): void => {
    bytes.set(new TextEncoder().encode(value), offset);
  };
  text(0, 'RIFF');
  view.setUint32(4, HEADER_BYTES - 8 + length, true);
  text(8, 'WAVEfmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, SAMPLE_RATE, true);
  view.setUint32(28, SAMPLE_RATE, true);
  view.setUint16(32, 1, true);
  view.setUint16(34, 8, true);
  text(36, 'data');
  view.setUint32(40, length, true);
  return bytes.buffer;
}
