# 试读批次续接

[校园版指南](README.md) · [题库质量与审校进度](bank-progress.md)

## 输入与校验

[试读加载器](../../site_app/campus_audit_reading.py)先校验基础快照摘要、题目标识唯一性及原有目录。没有追加目录时沿用基础快照。追加材料由部署方单独保管，公开仓库只提供程序与合成测试。

1. 将 `audit-batches` 放在快照同级。顺序清单 `uids.txt` 的原始字节必须符合程序固定的 SHA-256。换行变化也会影响摘要。
2. 从第 54 批连续接入，每批 20 题，截止第 100 批。命名规则为 `bNNN-<本批文件的 SHA-256>.json`，批号使用三位十进制。首批的 `previous` 指向基础快照摘要，后续逐批指向前一文件摘要。
3. 逐批核对 `batch`、`rows`、`checkpoint` 和 `receipt`。后两项需要 64 位小写十六进制字符串，另行保留原始凭据供人工核查。程序对这两个字段做格式校验。
4. 逐题核对顺序清单、连续序号、唯一标识、批号、类型、等级和非空 MSC 列表。新增行的 `kind` 必须为 `added`。符号链接、漏批、额外字段或重复标识均会导致校验失败。

## 故障恢复与验收

保留上次通过验证的完整快照和追加目录。校验失败先隔离有问题的批次及其后继，恢复已核验的连续前缀，再启动隔离实例。不要通过更改摘要常量、删除审校记录或重置题库来消除报错。

在 `community-web` 运行[续接测试](../../tests/test_audit_continuation.py)和[读权限测试](../../tests/test_campus_audit_reading.py)。

```sh
uv run --locked --with playwright==1.59.0 python -B -m pytest -q tests/test_audit_continuation.py tests/test_campus_audit_reading.py
```

核对新增题可读、原题审校状态保留、重复启动条数不增长、内容篡改后拒绝加载。试读条目进入展示索引后，仍需单独经过专家审校与发布流程。
