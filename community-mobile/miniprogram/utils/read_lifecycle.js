const { origin } = require('./net');

function fixtureMode() {
  const app = getApp();
  return Boolean(app && app.globalData && app.globalData.useFixture);
}

// Revalidate when returning from another page or from the background.
function readLifecycle(loadingState, changedState) {
  return {
    initRead() {
      this.readVisible = true;
      this.readShown = false;
      this.readEpoch = 0;
    },
    onShow() {
      if (!this.readShown) { this.readShown = true; return; }
      this.readVisible = true;
      return this.reload();
    },
    onHide() { this.readVisible = false; this.readEpoch++; },
    onUnload() { this.readVisible = false; this.readEpoch++; },
    beginRead() {
      const ticket = { epoch: ++this.readEpoch, server: origin(), fixture: fixtureMode() };
      this.setData({ ...(typeof loadingState === 'function' ? loadingState(this) : loadingState), readLoading: true });
      return ticket;
    },
    acceptRead(ticket) {
      if (!this.readVisible || this.readEpoch !== ticket.epoch) return false;
      if (origin() !== ticket.server || fixtureMode() !== ticket.fixture) {
        this.setData({ ...changedState, readLoading: false });
        return false;
      }
      return true;
    }
  };
}

module.exports = { readLifecycle };
