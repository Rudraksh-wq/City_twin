/** Spoken instructions through the browser. Silent, with no error, when the device has no voice. */
function voice(): SpeechSynthesisVoice | undefined {
  const voices = window.speechSynthesis?.getVoices() ?? [];
  // The instructions are English, so an English voice first; a Kannada voice if that is all.
  for (const wanted of ["en-IN", "en", "kn"]) {
    const found = voices.find((v) => v.lang.replace("_", "-").startsWith(wanted));
    if (found) return found;
  }
  return undefined;
}

export function say(text: string) {
  const chosen = voice();
  if (!chosen || !text) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = chosen;
  utterance.lang = chosen.lang;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}

export const hush = () => window.speechSynthesis?.cancel();
