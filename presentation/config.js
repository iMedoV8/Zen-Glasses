/* Live mode (key L on a demo slide) loads this address inside the glasses' lens.
   It must be on this laptop (localhost). Start the brain first (make brain). If it does not answer
   within 4 seconds, the deck plays media/<slide id>.mp4 if that recording exists, otherwise the replay.

   recordings: demo slides whose screen recording of the real app should play instead of the replay,
   by slide id (mine, people, teach, keys, ask, forget). Put the files in presentation/media/
   (not in git), for example media/keys.mp4, then add 'keys' here. */
window.ZEN_CONFIG = {
  liveUrl: 'https://localhost:8000/audience',
  recordings: []
};
