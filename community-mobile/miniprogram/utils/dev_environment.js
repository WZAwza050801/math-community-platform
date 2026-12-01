function isLocalDevtools() {
  try {
    if (typeof wx.getAccountInfoSync !== 'function') return false;
    const device = typeof wx.getDeviceInfo === 'function'
      ? wx.getDeviceInfo()
      : typeof wx.getSystemInfoSync === 'function' ? wx.getSystemInfoSync() : null;
    const account = wx.getAccountInfoSync();
    return !!device && device.platform === 'devtools' && account.miniProgram.envVersion === 'develop';
  } catch (_) { return false; }
}

function demoPort(value) {
  const raw = String(value === undefined || value === null ? '' : value).trim();
  if (!/^\d{1,5}$/.test(raw)) return null;
  const port = Number(raw);
  return port >= 1 && port <= 65535 ? port : null;
}

function localOrigin(port) { return `http://127.0.0.1:${port}`; }

module.exports = { isLocalDevtools, demoPort, localOrigin };
