# 表情素材与兼容约定

2026-11-29 使用 OpenAI 内置 imagegen 生成两张全新透明母版：`docs/worklog/l184/emoji-masters/compass-cat-generated.png` 和 `proof-monster-generated.png`。它们是本次新绘的替代素材；任务中提到的 `campus-compass-cat.png`、`proof-monster.png` 母版未在可访问文件中找到，也未使用或复制 AC 娘、雀魂等第三方角色。生成图不标称人工绘制或来源于上述缺失文件。

母版提示词：以数学社区表情为用途，分别绘制圆润奶油色和青绿色圆规猫、紫金色手持证明本的小怪兽；每张透明图按 3×3 排列同一角色的挥手、大笑、思考、惊讶、赞同、困倦、害羞、庆祝、证明完成九种表情，粗轮廓、留足透明间距，不含文字、水印或既有角色。生成方式：OpenAI 内置 imagegen（透明背景），非第三方代码或表情素材。

`docs/worklog/l184/split-original-emoji.py` 按九宫格拆分、清理低透明度杂点并缩放至 192×192 的独立透明 PNG。`docs/worklog/l184/emoji-review-light-dark.png` 是 18 张图在浅色和深色背景各 48px 的检查图；程序检查每张图片透明通道和至少 8px 留白。母版和最终图均保留，原图边界处的小怪兽采用拆分后重新居中留白。

稳定数据位于 `site_app/static/emoji/manifest.json`。正文写入 `:emoji[proof-monster-laugh]:` 等稳定 ID，名称、替代文字和文件路径可以后续变更，但已使用的 ID 不得重用或删除；更新素材时保留 ID 并检查旧帖。服务端根据白名单把已知 ID 渲染为图片，未知 ID 和代码内的标记保留原样。结构化 API 以既有 `type: text` 输出中文替代文本并附 `emojiId`，因此旧客户端至少能读到含义，不会因新类型丢失正文；实际设备和 App 的图片支持仍待联验。

面板首次打开才读取清单，只创建当前组图片；当前格式接受 PNG、WebP、GIF，添加 GIF 时须先把明确许可、稳定 ID、名称、替代文字、署名及文件登记到清单，再验证体积、解码和动效表现。静态资源为公开素材，不放置受限附件或私人数据。预览和发表均使用同一服务端解析和清单。
