/**
 * 内置头像列表：只允许用户在这 10 张里选择。
 * 前端展示与后端校验共用同一份 URL 白名单，避免任意 URL 注入。
 * URL 统一带版本号：同名文件被替换后，浏览器不会继续用旧缓存。
 */
const VERSION = '20261023-avatar';
const RAW = [
  { id: 'av-01', name: '橘猫', file: '/assets/avatars/av-01.svg' },
  { id: 'av-02', name: '小熊', file: '/assets/avatars/av-02.svg' },
  { id: 'av-03', name: '狐狸', file: '/assets/avatars/av-03.svg' },
  { id: 'av-04', name: '兔子', file: '/assets/avatars/av-04.svg' },
  { id: 'av-05', name: '熊猫', file: '/assets/avatars/av-05.svg' },
  { id: 'av-06', name: '企鹅', file: '/assets/avatars/av-06.svg' },
  { id: 'av-07', name: '小鸡', file: '/assets/avatars/av-07.svg' },
  { id: 'av-08', name: '柴犬', file: '/assets/avatars/av-08.svg' },
  { id: 'av-09', name: '考拉', file: '/assets/avatars/av-09.svg' },
  { id: 'av-10', name: '青蛙', file: '/assets/avatars/av-10.svg' }
];

const LIST = RAW.map(a => ({ id: a.id, name: a.name, url: a.file + '?v=' + VERSION }));

/** 把任意传入的 URL 归一化成“当前版本”的白名单 URL；不在白名单内返回 null */
function normalize(url) {
  const clean = String(url || '').split('?')[0].trim();
  const hit = RAW.find(a => a.file === clean);
  return hit ? hit.file + '?v=' + VERSION : null;
}

function isValid(url) {
  return !!normalize(url);
}

/** 随机分配一张内置头像（注册 / 老用户迁移用） */
function randomUrl() {
  return normalize(RAW[Math.floor(Math.random() * RAW.length)].file);
}

module.exports = { LIST, RAW, VERSION, isValid, normalize, randomUrl };
