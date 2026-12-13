# testslop

[English](README.md)

[![CI](https://github.com/LeeJUNhao791/testslop/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/LeeJUNhao791/testslop/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LeeJUNhao791/testslop?include_prereleases)](https://github.com/LeeJUNhao791/testslop/releases)
[![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

面向 Python unittest/pytest 源码的只读静态质量提示工具。只使用标准库 AST 解析，不导入、执行或改写被检测试。它补充 mutant-capsule 这类运行时工具，不重复实现变异测试引擎。

本次预览候选（GitHub tag）为 **v0.1.0-preview.2**；Python 打包会将此写法规范化为 **0.1.0rc2**，因此 wheel、sdist 和 CLI 显示后者。首版范围很窄，退出 0 不等于测试真实有效或整个仓库没有问题。

```sh
python -m pip install .
testslop check --base main --json
testslop check tests
testslop check path/to/test_file.py --json
```

要求 Python 3.11+，运行时只有标准库依赖。显式路径不要求 Git；`--base` 需要 Git 和已有提交的仓库。两种输入方式二选一。默认输出 Markdown，`--json` 输出单份结构化报告。

| 规则 | 检查内容 | 级别 |
| --- | --- | --- |
| TS001 | 仅含字面量、始终为真的断言，或已识别标准 unittest 方法中必定通过的字面量比较 | 可阻断 |
| TS002 | `try` 中的直接断言，被能捕获 `AssertionError` 的空 `except` 吞掉 | 可阻断 |
| TS003 | 明确叫 `sut`、`subject`、`system_under_test` 的变量直接绑定到已导入的 Mock/MagicMock/AsyncMock，后续断言引用了它 | 仅供人工检查 |

每条发现包含规则 ID、路径、行号/范围、理由、源码证据和修改建议。TS003 无法证明变量就是语义上的被测对象；需要人工判断。合法 I/O 边界 mock 不会仅因使用 mock 而被判错。`assertIsNotNone` 等空值契约、已识别 `raises/assertRaises`、自定义断言辅助、合法预期异常流程和条件 skip 不会被一概视为虚假测试。

```python
# 合成 TS001 示例
def test_total():
    assert 1 == 1
```

```text
testslop check fixtures/corpus/test_literals.py
# blocking TS001 fixtures/corpus/test_literals.py:5
# exit 1
```

[完整 JSON 示例](docs/examples/blocking.json) · [Markdown 示例](docs/examples/blocking.md) · [规则边界](docs/rules.md)

| 退出码 | 含义 |
| --- | --- |
| 0 | 声明的受支持范围内，没有可阻断发现；仍可能有人工提示 |
| 1 | 有确定规则命中，且没有输入/范围错误 |
| 2 | 无法完成声明的检查，例如参数、Git、读取、解析、编码错误或不支持输入；已有发现仍保留 |

JSON 明确区分逐文件错误、发现、覆盖范围和 Git 范围。相同源码字节和 Git 状态的排序稳定。没有变更测试时会明确写出空选择，不冒充全仓 clean；显式目录没有找到受检文件时退出 2。

`--base main` 比较 **当前工作区字节** 与 `merge-base(main, HEAD)`，包含已暂存、未暂存和未被忽略的新测试文件。报告记录 base/merge-base/HEAD、dirty 状态、原始重命名路径、变更行和当前文件 SHA-256。Git 只读，关闭 external diff、textconv 和可选索引刷新。只报告与变更断言、try 或 mock 使用范围相交的发现；纯重命名不会重新报出旧问题；删除只记录，不读取已删文件。变更行由逐字节行 `SequenceMatcher(autojunk=False)` 计算，不宣称与 Git hunk 算法完全一致。读取过程不是原子快照。

目录和 Git 模式按 `test*.py` / `*_test.py` 文件名选择；`test_widget.test.js`、`WidgetTest.kt` 等测试形状的其他语言输入会退出 2，其他名称会列为忽略。显式 Python 文件可使用任意名称。目录模式跳过常见依赖、构建和缓存目录。[具体规则边界](docs/rules.md)。

首版识别模块级 `test_*` 函数、`Test*` 类方法，以及直接导入的 `unittest.TestCase` 子类方法。不做动态收集、可达性证明、跨函数推断或任意别名推断。JS/Kotlin、其余候选规则、自动改写和 LLM 接入均未实现。

接收者发生可见名称重绑定后，不再假设它调用的是标准 unittest 方法。显式定制 `failureException` 时，TS002 不会假称 unittest 调用抛出 AssertionError；Python `assert` 的判断仍独立保留。未知或非文本编码声明会形成逐文件错误并退出 2。

![真实 CLI 输出的编辑转录，输入为合成样例](docs/demo.gif)

15 秒 GIF 是真实 CLI 输出的**编辑转录**，输入均为明确标注的合成样例，排版和停留时间经过编辑，不是实际 PR、设备或终端窗口录像。[原始命令和输出](docs/demo-transcript.json)；[实测性能与口径](docs/benchmark.md)。100ms 只是目标，不能当成速度承诺。

GIF、转录和性能数据保留为 **0.1.0rc1 基线**；本次候选未重测性能。

```sh
python -m unittest discover -s tests -v
testslop check tests --json
python -m pip install build
python -m build
python tools/verify_packages.py
```

CI 定义覆盖 Linux/Windows、Python 3.11/3.13；本地通过与远端 CI 通过是不同证据。[参与贡献](CONTRIBUTING.md) · [安全说明](SECURITY.md) · [MIT 许可](LICENSE)。
