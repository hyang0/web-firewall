# Windows Firewall Web Manager

一个基于 Flask 的 Windows 防火墙入站规则 Web 管理工具，用于在本机浏览器中查看、启用、禁用、删除和导出入站防火墙规则。

## 功能特性

- 查看所有 Windows 防火墙入站规则
- 按规则名称、显示名称、端口、程序、远程地址搜索
- 启用或禁用指定入站规则
- 删除指定入站规则
- 将单条规则导出为可执行的 `netsh advfirewall` `.bat` 脚本
- 仅监听 `127.0.0.1`，避免外部网络访问

## 运行环境

- Windows 8 / Windows Server 2012 或更高版本
- Python 3.8+
- PowerShell 4.0+
- Windows `NetSecurity` PowerShell 模块
- 管理员权限

## 安装

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 启动

```bash
python app.py
```

启动后访问：

```text
http://127.0.0.1:5000
```

如果未以管理员身份运行，程序会尝试触发 UAC 提权后重新启动。

## API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/` | Web 管理界面 |
| `GET` | `/api/inbound-rules` | 获取入站规则列表 |
| `POST` | `/api/inbound-rules/<name>/enable` | 启用规则 |
| `POST` | `/api/inbound-rules/<name>/disable` | 禁用规则 |
| `DELETE` | `/api/inbound-rules/<name>` | 删除规则 |
| `GET` | `/api/inbound-rules/<name>/export` | 导出规则为 `.bat` 文件 |

## 安全注意事项

- 请仅在可信本机环境运行。
- 不要将监听地址改为 `0.0.0.0` 或暴露到公网。
- 删除防火墙规则不可恢复，操作前请确认规则用途。
- 本项目面向本机管理员使用，不包含多用户认证系统。

## 许可证

本项目使用 MIT License。
