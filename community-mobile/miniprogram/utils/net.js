const { callApi, createSession, expireSession } = require("./client");

function origin() {
  const app = getApp();
  return (app && app.globalData && app.globalData.apiBase) || "http://127.0.0.1:8000";
}

function wxFetch(url, options) {
  return new Promise((resolve, reject) => {
    wx.request({
      url,
      method: options.method || "GET",
      header: options.headers,
      data: options.body ? JSON.parse(options.body) : undefined,
      success(res) {
        resolve({
          status: res.statusCode,
          ok: res.statusCode >= 200 && res.statusCode < 300,
          json: async () => res.data
        });
      },
      fail: reject
    });
  });
}

function loadSession() {
  const raw = wx.getStorageSync("community.session");
  if (!raw) return createSession();
  try {
    const session = JSON.parse(raw);
    if (session && session.token && (!session.server || session.server !== origin())) {
      const cleared = expireSession(session, session.server || null);
      saveSession(cleared);
      return cleared;
    }
    return session;
  } catch (error) {
    return createSession();
  }
}

function saveSession(session) {
  wx.setStorageSync("community.session", JSON.stringify(session));
}

function request(path, options) {
  const session = loadSession();
  return callApi(wxFetch, origin(), {
    path,
    method: options && options.method,
    json: options && options.json,
    token: session.token || undefined
  });
}

module.exports = { origin, loadSession, saveSession, request };
