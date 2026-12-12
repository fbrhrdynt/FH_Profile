module.exports = {
  apps: [{
    name: 'febro',
    out_file: '/home/ubuntu/codex/logs/febro-out.log',
    error_file: '/home/ubuntu/codex/logs/febro-error.log',
    script: './server.js',
    cwd: '/opt/febro',
    instances: 1,
    exec_mode: 'fork',
    autorestart: true,
    max_memory_restart: '250M',
    env: {
      NODE_ENV: 'production',
      HOST: '127.0.0.1',
      PORT: '3090',
      DATA_DIR: '/opt/febro/data',
      COOKIE_SECURE: '1',
      // febro.id is managed from Febro One; 'on' reopens the browser admin at /admin.
      FEBRO_ADMIN_WEB: 'off',
      FEBRO_ONE_URL: 'https://one.febro.id'
    }
  }]
};
