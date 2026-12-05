const { request, origin } = require('../../utils/net');
const { readLifecycle } = require('../../utils/read_lifecycle');
const { ID, positive, identity, sameIdentity, snapshot } = require('../../utils/published_catalog');

function number(value) {
  if (!/^\d+$/.test(String(value || ''))) return null;
  const parsed=Number(value); return positive(parsed) ? parsed : null;
}
function fixtureMode() {
  const app=getApp();return Boolean(app && app.globalData && app.globalData.useFixture);
}
Page({
  data: {item:null,message:'',returnFloor:null,readLoading:false,showNewsFallback:false},
  ...readLifecycle({item:null,message:'正在核对已批准问题…',returnFloor:null},
    {item:null,message:'数据来源已变化，请重试。',returnFloor:null}),
  onLoad(query) {
    this.initRead();
    this.uid=typeof query.uid==='string' && ID.test(query.uid) ? query.uid : '';
    this.floor={topicId:number(query.topicId),postNumber:number(query.postNumber)};
    this.setData({showNewsFallback:getCurrentPages().length===1});
    return this.reload();
  },
  onHide() {
    this.readVisible=false;this.readEpoch++;
    this.setData({item:null,returnFloor:null,message:'返回后重新核对已批准问题。',readLoading:false});
  },
  onUnload() {this.readVisible=false;this.readEpoch++;},
  async reload() {
    const ticket=this.beginRead();
    const viewer=identity();
    this.snapshotIdentity=null;
    if (!this.uid) {
      this.setData({item:null,returnFloor:null,message:'问题链接不完整，请从讨论重新打开。',readLoading:false});return;
    }
    if (fixtureMode()) {
      this.setData({item:null,returnFloor:null,message:'离线演示没有已批准问题，请连接网站。',readLoading:false});return;
    }
    if (!viewer) {
      this.setData({item:null,returnFloor:null,message:'账号或会话无法核对，请重新加载。',readLoading:false});return;
    }
    let result;
    try { result=await request(`/api/v1/published-problems/${encodeURIComponent(this.uid)}`); }
    catch (_) { result={ok:false,status:0}; }
    if (!this.acceptRead(ticket)) return;
    if (!sameIdentity(viewer,identity())) {
      this.setData({item:null,returnFloor:null,message:'账号或会话已变化，请重新加载。',readLoading:false});return;
    }
    const item=result.ok ? snapshot(result.body,this.uid) : null;
    if (!item) {
      this.setData({item:null,returnFloor:null,message:result.status===404?'问题已撤下或不可用。':'已批准问题暂不可用，请重试。',readLoading:false});return;
    }
    const returned=this.floor.topicId && this.floor.postNumber && item.discussions.some(d=>d.topicId===this.floor.topicId)
      ? this.floor : null;
    this.snapshotIdentity=viewer;this.snapshotServer=ticket.server;this.snapshotEpoch=ticket.epoch;
    this.setData({item,message:'',returnFloor:returned,readLoading:false});
  },
  current() {
    if (!this.readVisible || this.data.readLoading || !this.data.item) return false;
    if (this.readEpoch !== this.snapshotEpoch || origin() !== this.snapshotServer || fixtureMode() ||
        !sameIdentity(this.snapshotIdentity, identity())) {
      this.readEpoch++;
      this.snapshotIdentity = null;
      this.setData({item:null,returnFloor:null,message:'账号、会话或数据来源已变化，请重新加载。',readLoading:false});
      return false;
    }
    return true;
  },
  onShareAppMessage() {
    if (!this.current()) return {title:'数学社区',path:'/pages/news/index'};
    return {title:`已批准问题 ${this.data.item.uid}`,path:`/pages/published/detail?uid=${encodeURIComponent(this.data.item.uid)}`};
  },
  goNews() {wx.switchTab({url:'/pages/news/index'});},
  copyStatement() {if (this.current() && this.data.item.statementCopy) wx.setClipboardData({data:this.data.item.statementCopy});},
  copySource(event) {
    const url=event.currentTarget.dataset.url;
    if (this.current() && this.data.item.sources.includes(url)) wx.setClipboardData({data:url});
  },
  openFloor() {
    if (!this.current() || !this.data.returnFloor) return;
    const floor=this.data.returnFloor;
    if (!this.data.item.discussions.some(item=>item.topicId===floor.topicId)) return;
    wx.navigateTo({url:`/pages/discussion/detail?topicId=${floor.topicId}&postNumber=${floor.postNumber}`});
  },
  openDiscussion(event) {
    if (!this.current()) return;
    const topic=number(event.currentTarget.dataset.topic);
    if (!topic || !this.data.item.discussions.some(item=>item.topicId===topic)) return;
    wx.navigateTo({url:`/pages/discussion/detail?topicId=${topic}&postNumber=1`});
  }
});
