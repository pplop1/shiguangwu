/**
 * PM2 进程配置（Linux 服务器部署用）
 *
 *   pm2 start ecosystem.config.js
 *   pm2 logs shiguangwu
 *   pm2 restart shiguangwu
 *   pm2 save && pm2 startup     # 开机自启
 *
 * 为什么用 fork + instances:1：
 * 本项目把运行期状态放在进程内存里（站长令牌 ownerSessions、访问密码通行证密钥、
 * gzip/brotli 缓存）。开多实例会各存一份，导致"在这台登录、那台不认"，
 * 所以固定单实例；并发够用，真要横向扩展得先把会话挪到外部存储。
 */
module.exports = {
  apps: [
    {
      name: 'shiguangwu',
      script: 'server/server.js',
      cwd: __dirname,
      exec_mode: 'fork',
      instances: 1,
      autorestart: true,
      max_restarts: 20,
      min_uptime: '10s',
      max_memory_restart: '512M',
      watch: false,
      env: {
        NODE_ENV: 'production',
        PORT: 4000
      },
      error_file: 'data/logs/pm2-error.log',
      out_file: 'data/logs/pm2-out.log',
      merge_logs: true,
      time: true
    }
  ]
};
