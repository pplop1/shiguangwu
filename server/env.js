/**
 * ============================================================
 *  极简 .env 加载  server/env.js
 *
 *  零依赖，20 行。必须在 config.js 之前 require：
 *  config.js 里 `process.env.PORT` 是在 require 时就求值的，
 *  晚一步加载就读不到 .env 里的值。
 *
 *  规则（够用就好，不追求完整 dotenv 语法）：
 *    KEY=value             → process.env.KEY = value
 *    KEY="a b"             → 去掉成对引号
 *    # 开头 / 空行          → 跳过
 *    已存在的环境变量不覆盖   → 命令行传参优先于 .env
 * ============================================================
 */

const fs = require('fs');
const path = require('path');

const FILE = path.join(__dirname, '..', '.env');

try {
  if (fs.existsSync(FILE)) {
    const lines = fs.readFileSync(FILE, 'utf8').split(/\r?\n/);
    for (const raw of lines) {
      const line = raw.trim();
      if (!line || line.charAt(0) === '#') continue;
      const eq = line.indexOf('=');
      if (eq <= 0) continue;

      const key = line.slice(0, eq).trim();
      let value = line.slice(eq + 1).trim();
      if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) continue;

      // 去掉成对引号
      if (value.length >= 2) {
        const q = value.charAt(0);
        if ((q === '"' || q === "'") && value.charAt(value.length - 1) === q) {
          value = value.slice(1, -1);
        }
      }

      // 命令行/系统环境变量优先
      if (process.env[key] === undefined) process.env[key] = value;
    }
  }
} catch (e) {
  // .env 读不了不影响启动（配置本来就可以只用环境变量）
}

module.exports = { FILE };
