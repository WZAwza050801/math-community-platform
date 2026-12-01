const { isLocalDevtools, demoPort, localOrigin } = require('./utils/dev_environment');

App({
  globalData: {
    apiBase: "http://127.0.0.1:8000",
    useFixture: false
  },
  onLaunch() {
    if (!isLocalDevtools()) return;
    try {
      const port = demoPort(wx.getStorageSync('community.devPort'));
      if (port) this.globalData.apiBase = localOrigin(port);
    } catch (_) { /* Keep the default when local configuration cannot be read. */ }
  }
})
