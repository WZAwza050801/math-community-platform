# L104 本机 PNG 图片发表

日期：2026-11-27。Windows；Python 3.12、uv 和 `uv.lock`；Node 22、Flutter 项目锁文件；隔离 SQLite 和合成图片，不接触正式服务。

## 实现

- 网站 `site_app/image_uploads.py` 限定单张静态 PNG、最大 2 MB、最长边 4096、800 万像素，解码验证后重新编码并清除图像元数据；Pillow 依赖及锁文件一起更新。
- `site_app/db.py` 和 `writes.py` 为当前已验证、允许发表的账号暂存图片；cookie 请求校验 CSRF，bearer 使用本人身份；暂存记录 24 小时后不可再绑定，最多五张待用、一次最多三张，重复上传标识必须对应相同原始字节。注销时清除本人暂存记录。
- 主题或回复与图片原子绑定，失败回滚；审核未通过以及楼层、讨论或专题撤下时不能公开读取。网页发表和引用表单目前提供一张图片的选择、上传、重试与移除，并在表单报错时保留正文和图片。
- 仅 `SITE_ENV=dev/test` 启用上传入口；不提供正式存储、私有附件、PDF 上传或移动端上传。过期暂存文件在该作者后续上传时清理，尚无全局定时清理，故不适合正式环境。
- `tests/test_user_image_upload.py` 增加鉴权、重复、归属、审核、撤下、格式、尺寸、元数据、过期和回滚测试。`scripts/joint_acceptance.mjs` 和 `app/test/joint_acceptance_test.dart` 验证同一张新上传的合成图片与同一楼层在网站、小程序数据模型、Flutter 的公开读取。

## 验证

- 根目录 `. .\enter-community-env.ps1`；`community-web` 下 `uv run --locked pytest tests/test_user_image_upload.py -q`：14 passed。
- 根目录 `node community-mobile\scripts\joint_acceptance.mjs`：`ok: true`；新图片同属 102#12，网站链接、小程序模型和 Flutter 客户端读取一致，Flutter 实际读取 PNG 字节；两项跨端 Flutter 用例通过。
- 隔离 Chrome 与新 SQLite，登录合成账号，选择合成 PNG、上传、发表引用并在新楼层读取附件成功；控制台仅已有 `/favicon.ico` 404。未连接用户浏览器或真实账号。
- `node --check community-web\site_app\static\image_upload.js` 通过；Flutter `analyze` 无问题。
- `community-web` 下 `uv run --locked pytest -q`：178 passed、1 项依赖弃用警告。最初回归中 4 项因未登录页面缓存头变更而失败，恢复原有未登录响应后重跑通过。
- `community-mobile/app` 下 `flutter build apk --debug`：构建成功，`build/app/outputs/flutter-apk/app-debug.apk` SHA-256 为 `11bfb2f2bb0734a989fb94c9c1dd286b5bbad90622244fb0c1c37e7f7440d311`。`flutter devices` 未发现 Android 设备。
- Flutter 全量测试与网页测试、Android 构建并行时，`live_api_test.dart` 的退回稿跨审核用例失败；同一用例单独重跑通过，首次失败原因未确定。随后 `flutter test --concurrency=1 --reporter expanded`：177 passed、2 skipped；这两项依赖隔离 API，已通过前述联合验收脚本执行。

## 限制和交接

小程序微信开发者工具的完整 GUI 编译、图片原生预览和真机仍待验证；iOS/Mac、真实身份、论坛适配、正式存储和部署另行处理。既有用户演示服务不自动加载新代码，演示需重启对应隔离进程。代码及此记录需逐项同步到独立 `community-local-baseline` 并校验；与服务器检出不自动同步，未推送或发布。处理图片时参考 [Pillow 安全说明](https://pillow.readthedocs.io/en/stable/handbook/security.html) 和 [Starlette 请求流说明](https://www.starlette.io/requests/)。
