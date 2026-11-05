/**
 * 单公司事实面板数据访问。
 *
 * 走桌面桥接的只读端点；静态预览（file://）没有桥接，必须明确报错，
 * 不能用演示财务数字冒充真实公司。
 */

import { BridgeError, resolveBridge } from "./httpClient";
import type { CompanyPanel } from "../lib/company";

export async function fetchCompanyPanel(symbol: string): Promise<CompanyPanel> {
  if (!/^\d{6}$/.test(symbol)) {
    throw new BridgeError("股票代码必须是六位数字");
  }
  const { mode, config } = resolveBridge();
  if (mode !== "live_backend" || !config) {
    throw new BridgeError("财务事实需要桌面版本地服务；当前是静态预览");
  }
  const response = await fetch(`${config.baseUrl}/api/research/company/${symbol}`, {
    headers: { "x-investment-os-token": config.token },
  });
  if (!response.ok) {
    throw new BridgeError(`财务事实读取失败（HTTP ${response.status}）`, response.status);
  }
  return (await response.json()) as CompanyPanel;
}
