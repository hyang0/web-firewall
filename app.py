import base64
import ctypes
import json
import subprocess
import sys
from urllib.parse import quote, unquote

from flask import Flask, Response, jsonify, render_template

app = Flask(__name__)


def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except OSError:
        return False


def run_powershell(script: str) -> str:
    script = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n" + script
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-EncodedCommand",
            encoded,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        error = result.stderr.strip() or result.stdout.strip() or "PowerShell command failed"
        raise RuntimeError(error)
    return result.stdout


def ps_single_quoted(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def require_admin():
    if not is_admin():
        return jsonify(success=False, error="请以管理员身份运行本程序后再执行该操作"), 403
    return None


@app.route("/")
def index():
    return render_template("index.html", is_admin=is_admin())


@app.route("/api/inbound-rules")
def get_inbound_rules():
    try:
        script = r'''
$ErrorActionPreference = "Stop"
$rules = Get-NetFirewallRule -Direction Inbound | ForEach-Object {
    $rule = $_
    $af = Get-NetFirewallAddressFilter -AssociatedNetFirewallRule $rule
    $pf = Get-NetFirewallPortFilter -AssociatedNetFirewallRule $rule
    $appf = Get-NetFirewallApplicationFilter -AssociatedNetFirewallRule $rule -ErrorAction SilentlyContinue
    $svcf = Get-NetFirewallServiceFilter -AssociatedNetFirewallRule $rule -ErrorAction SilentlyContinue

    [PSCustomObject]@{
        Name          = $rule.Name
        DisplayName   = $rule.DisplayName
        Description   = $rule.Description
        Enabled       = $rule.Enabled.ToString().ToLower()
        Action        = $rule.Action.ToString().ToLower()
        Protocol      = $pf.Protocol
        LocalPort     = if ($pf.LocalPort -is [array]) { $pf.LocalPort -join "," } else { $pf.LocalPort }
        RemotePort    = if ($pf.RemotePort -is [array]) { $pf.RemotePort -join "," } else { $pf.RemotePort }
        LocalAddress  = if ($af.LocalAddress -is [array]) { $af.LocalAddress -join "," } else { $af.LocalAddress }
        RemoteAddress = if ($af.RemoteAddress -is [array]) { $af.RemoteAddress -join "," } else { $af.RemoteAddress }
        Profile       = $rule.Profile.ToString().ToLower()
        Program       = if ($appf.Program) { $appf.Program } else { "Any" }
        Service       = if ($svcf.Service) { $svcf.Service } else { "Any" }
    }
}
if ($null -eq $rules) { "[]" } else { $rules | ConvertTo-Json -Depth 4 }
'''
        output = run_powershell(script)
        rules = json.loads(output.strip()) if output.strip() else []
        if not isinstance(rules, list):
            rules = [rules]
        return jsonify(success=True, data=rules)
    except Exception as exc:
        return jsonify(success=False, error=str(exc)), 500


@app.route("/api/inbound-rules/<path:name>/enable", methods=["POST"])
def enable_rule(name: str):
    admin_error = require_admin()
    if admin_error:
        return admin_error
    try:
        rule_name = ps_single_quoted(unquote(name))
        run_powershell(f"$ErrorActionPreference = 'Stop'; Set-NetFirewallRule -Name {rule_name} -Enabled True")
        return jsonify(success=True)
    except Exception as exc:
        return jsonify(success=False, error=str(exc)), 500


@app.route("/api/inbound-rules/<path:name>/disable", methods=["POST"])
def disable_rule(name: str):
    admin_error = require_admin()
    if admin_error:
        return admin_error
    try:
        rule_name = ps_single_quoted(unquote(name))
        run_powershell(f"$ErrorActionPreference = 'Stop'; Set-NetFirewallRule -Name {rule_name} -Enabled False")
        return jsonify(success=True)
    except Exception as exc:
        return jsonify(success=False, error=str(exc)), 500


@app.route("/api/inbound-rules/<path:name>", methods=["DELETE"])
def delete_rule(name: str):
    admin_error = require_admin()
    if admin_error:
        return admin_error
    try:
        rule_name = ps_single_quoted(unquote(name))
        run_powershell(f"$ErrorActionPreference = 'Stop'; Remove-NetFirewallRule -Name {rule_name}")
        return jsonify(success=True)
    except Exception as exc:
        return jsonify(success=False, error=str(exc)), 500


@app.route("/api/inbound-rules/<path:name>/export")
def export_rule(name: str):
    try:
        raw_name = unquote(name)
        rule_name = ps_single_quoted(raw_name)
        script = f'''
$ErrorActionPreference = "Stop"
$rule = Get-NetFirewallRule -Name {rule_name} -ErrorAction Stop
if ($rule.Direction -ne "Inbound") {{ throw "只支持导出入站规则" }}
$af = Get-NetFirewallAddressFilter -AssociatedNetFirewallRule $rule
$pf = Get-NetFirewallPortFilter -AssociatedNetFirewallRule $rule
$appf = Get-NetFirewallApplicationFilter -AssociatedNetFirewallRule $rule -ErrorAction SilentlyContinue
$svcf = Get-NetFirewallServiceFilter -AssociatedNetFirewallRule $rule -ErrorAction SilentlyContinue

$lines = @(
    "@echo off",
    "echo Importing firewall rule: $($rule.DisplayName)",
    "echo ------------------------------------------------",
    ""
)

$cmd = "netsh advfirewall firewall add rule"
$ruleName = $rule.DisplayName -replace '"', "'"
if (-not $ruleName) {{ $ruleName = $rule.Name -replace '"', "'" }}
$cmd += ' name="' + $ruleName + '"'
$cmd += " dir=in"
$cmd += " action=" + $rule.Action.ToString().ToLower()
$cmd += " enable=" + $(if ($rule.Enabled -eq "True") {{ "yes" }} else {{ "no" }})
$cmd += " profile=" + ($rule.Profile.ToString().ToLower() -replace " ", "")

if ($rule.Description) {{
    $desc = $rule.Description -replace '"', "'"
    $cmd += ' description="' + $desc + '"'
}}
if ($appf.Program -and $appf.Program -ne "Any") {{
    $prog = $appf.Program -replace '"', "'"
    $cmd += ' program="' + $prog + '"'
}}
if ($svcf.Service -and $svcf.Service -ne "Any") {{ $cmd += " service=" + $svcf.Service }}

$la = if ($af.LocalAddress -is [array]) {{ $af.LocalAddress -join "," }} else {{ $af.LocalAddress }}
if ($la -and $la -ne "Any") {{ $cmd += " localip=" + $la }}

$ra = if ($af.RemoteAddress -is [array]) {{ $af.RemoteAddress -join "," }} else {{ $af.RemoteAddress }}
if ($ra -and $ra -ne "Any") {{ $cmd += " remoteip=" + $ra }}

if ($pf.Protocol -and $pf.Protocol -ne "Any") {{ $cmd += " protocol=" + $pf.Protocol.ToString().ToLower() }}

$lp = if ($pf.LocalPort -is [array]) {{ $pf.LocalPort -join "," }} else {{ $pf.LocalPort }}
if ($lp -and $lp -ne "Any") {{ $cmd += " localport=" + $lp }}

$rp = if ($pf.RemotePort -is [array]) {{ $pf.RemotePort -join "," }} else {{ $pf.RemotePort }}
if ($rp -and $rp -ne "Any") {{ $cmd += " remoteport=" + $rp }}

$lines += $cmd
$lines += ""
$lines += "echo Done."
$lines += "pause"
$lines -join "`r`n"
'''
        output = run_powershell(script)
        filename = f"fw_rule_{raw_name}.bat"
        return Response(
            output,
            mimetype="application/octet-stream",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
        )
    except Exception as exc:
        return jsonify(success=False, error=str(exc)), 500


if __name__ == "__main__":
    if sys.platform == "win32" and not is_admin():
        print("当前未以管理员运行，正在请求提升权限...")
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, __file__, None, 1)
        sys.exit(0)

    app.run(host="127.0.0.1", port=5000, debug=False)
