/* Live mode (key L on a demo slide) loads this address inside the glasses' lens.
   It must be on this laptop (localhost). Start the brain first (make brain). If it does not answer
   within 4 seconds, the deck plays media/<slide id>.mp4 if that recording exists, otherwise the replay.

   recordings: demo slides whose screen recording of the real app should play instead of the replay,
   by slide id (mine, day). Put the files in presentation/media/
   (not in git), for example media/day.mp4, then add 'day' here. */
window.ZEN_CONFIG = {
  liveUrl: 'https://localhost:8443/audience',
  recordings: []
};
