"""
打飞机 — Sky Raiders
街机风格 2D 射击游戏 (pygame-ce)

控制:
    ← → 或 A D    移动飞船
    ↑ ↓ 或 W S    上下移动
    空格           射击
    Shift          慢速精确移动
    P / Esc        暂停 / 退出
    R              游戏结束后重新开始

特性:
    - 程序化绘制(无外部资源): 玩家/敌机/Boss/道具全部用几何图形
    - 粒子爆炸 + 屏幕震动 + 拖尾
    - 三种敌机 + Boss + 三种道具(火量升级/护盾/炸弹)
    - 星空背景(视差滚动) + 闪烁
    - 波次系统 + 难度递增 + 高分本地记录
"""

import pygame
import numpy as np
import math
import random
import os
import sys

# ══════════════════════════════════════════════════════════════
#  配置
# ══════════════════════════════════════════════════════════════
# 必须在 pygame.init() 之前调用，否则 mixer 会被默认 44100 初始化，
# 导致按 22050 合成的音效以 2 倍速 / 高八度播放。
try:
    pygame.mixer.pre_init(22050, -16, 2, 256)
except Exception:
    pass

# 中文字体探测（macOS / Windows / Linux 依次回退）
CJK_FONT_CANDIDATES = [
    "PingFang SC", "Hiragino Sans GB", "STHeiti", "Heiti SC",
    "Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC",
    "WenQuanYi Zen Hei", "SimHei",
]
ACTIVE_FONT = None  # 由 Game.__init__ 注入

def pick_cjk_font():
    for name in CJK_FONT_CANDIDATES:
        path = pygame.font.match_font(name)
        if path:
            return name
    return None

WIDTH, HEIGHT = 480, 720
FPS = 60
TITLE = "Sky Raiders  \u2014  \u6253\u98de\u673a"

# 调色板 (霓虹街机风)
COL_BG_TOP    = (8, 6, 28)
COL_BG_BOT    = (22, 10, 48)
COL_PLAYER    = (80, 220, 255)
COL_PLAYER_2  = (40, 140, 220)
COL_CORE      = (255, 255, 255)
COL_THRUST    = (255, 180, 40)
COL_ENEMY_A   = (255, 90, 110)     # 小型 红色
COL_ENEMY_B   = (180, 120, 255)    # 中型 紫色
COL_ENEMY_C   = (255, 200, 60)     # 重型 金色
COL_BOSS      = (255, 70, 70)
COL_BULLET_P  = (180, 255, 255)
COL_BULLET_E  = (255, 160, 80)
COL_SHIELD    = (120, 255, 200)
COL_TEXT      = (240, 240, 255)
COL_TEXT_DIM  = (140, 140, 170)
COL_HUD       = (90, 200, 255)
COL_DANGER    = (255, 80, 80)
COL_POWER_R   = (255, 120, 120)    # 火力
COL_POWER_S   = (120, 255, 200)    # 护盾
COL_POWER_B   = (255, 230, 100)    # 炸弹

HS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skyraiders_hi.txt")

# ══════════════════════════════════════════════════════════════
#  工具函数
# ══════════════════════════════════════════════════════════════
def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v

def lerp(a, b, t):
    return a + (b - a) * t

def ease_out_cubic(t):
    return 1 - (1 - t) ** 3

def vec_len(x, y):
    return math.hypot(x, y)

def normalize(x, y):
    l = math.hypot(x, y)
    if l < 1e-6:
        return 0.0, 0.0
    return x / l, y / l

# ══════════════════════════════════════════════════════════════
#  资源: 程序化绘制精灵 (缓存到 Surface)
# ══════════════════════════════════════════════════════════════
def make_player_sprite():
    w, h = 44, 48
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w // 2
    # 机翼
    pygame.draw.polygon(s, COL_PLAYER_2, [(2, h-14), (12, h-28), (32, h-28), (w-2, h-14), (28, h-8), (16, h-8)])
    # 机身
    pygame.draw.polygon(s, COL_PLAYER, [(cx, 2), (cx-9, h-10), (cx-6, h-6), (cx+6, h-6), (cx+9, h-10)])
    # 高光
    pygame.draw.polygon(s, COL_CORE, [(cx, 6), (cx-3, h-16), (cx+3, h-16)])
    # 驾驶舱
    pygame.draw.circle(s, (10, 30, 60), (cx, 18), 4)
    pygame.draw.circle(s, (120, 200, 255), (cx, 18), 4, 1)
    # 尾喷口
    pygame.draw.rect(s, (200, 120, 30), (cx-4, h-8, 8, 4))
    return s.convert_alpha()

def make_enemy_sprite(kind):
    """kind: 'A' small, 'B' medium, 'C' heavy"""
    if kind == 'A':
        w, h = 32, 30
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        cx = w // 2
        col = COL_ENEMY_A
        pygame.draw.polygon(s, col, [(cx, h-2), (2, 10), (cx-6, 2), (cx+6, 2), (w-2, 10)])
        pygame.draw.polygon(s, (255, 200, 200), [(cx, h-6), (cx-4, 8), (cx+4, 8)])
        pygame.draw.circle(s, (60, 0, 0), (cx, 12), 3)
    elif kind == 'B':
        w, h = 40, 38
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        cx = w // 2
        col = COL_ENEMY_B
        pygame.draw.polygon(s, col, [(cx, h-2), (4, 14), (2, 6), (cx-8, 2), (cx+8, 2), (w-2, 6), (w-4, 14)])
        pygame.draw.polygon(s, (220, 200, 255), [(cx, h-6), (cx-6, 10), (cx+6, 10)])
        pygame.draw.circle(s, (40, 0, 60), (cx, 14), 4)
        pygame.draw.rect(s, (255, 255, 255), (cx-8, 8, 3, 3))
        pygame.draw.rect(s, (255, 255, 255), (cx+5, 8, 3, 3))
    else:  # 'C' heavy
        w, h = 52, 46
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        cx = w // 2
        col = COL_ENEMY_C
        pygame.draw.polygon(s, col, [(cx, h-2), (6, 20), (2, 8), (cx-14, 2), (cx+14, 2), (w-2, 8), (w-6, 20)])
        pygame.draw.polygon(s, (255, 240, 180), [(cx, h-8), (cx-10, 14), (cx+10, 14)])
        pygame.draw.rect(s, (40, 30, 0), (cx-3, 10, 6, 8))
        pygame.draw.circle(s, (255, 100, 60), (10, 18), 4)
        pygame.draw.circle(s, (255, 100, 60), (w-10, 18), 4)
    return s.convert_alpha()

def make_boss_sprite():
    w, h = 160, 110
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w // 2
    # 主翼
    pygame.draw.polygon(s, (120, 30, 30), [(cx, h-4), (4, 40), (10, 16), (cx-30, 4), (cx-10, 0), (cx+10, 0), (cx+30, 4), (w-10, 16), (w-4, 40)])
    pygame.draw.polygon(s, COL_BOSS, [(cx, h-10), (16, 42), (16, 20), (cx-26, 8), (cx+26, 8), (w-16, 20), (w-16, 42)])
    # 装甲高光
    pygame.draw.polygon(s, (255, 180, 180), [(cx, h-16), (cx-18, 22), (cx+18, 22)])
    # 中央核心
    pygame.draw.circle(s, (40, 0, 0), (cx, 38), 12)
    pygame.draw.circle(s, (255, 220, 100), (cx, 38), 8)
    pygame.draw.circle(s, COL_CORE, (cx, 38), 3)
    # 侧炮
    pygame.draw.rect(s, (200, 60, 60), (14, 30, 10, 16))
    pygame.draw.rect(s, (200, 60, 60), (w-24, 30, 10, 16))
    return s.convert_alpha()

def make_bullet_sprite(color, w=4, h=14):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(s, color, (0, 0, w, h), border_radius=2)
    pygame.draw.rect(s, COL_CORE, (w//4, 2, w//2, h-4), border_radius=1)
    return s.convert_alpha()

def make_powerup_sprite(kind):
    w = h = 26
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    col = {'R': COL_POWER_R, 'S': COL_POWER_S, 'B': COL_POWER_B}[kind]
    # 旋转方块背景
    pts = []
    for i in range(4):
        a = math.radians(45 + i*90)
        pts.append((w/2 + 10*math.cos(a), h/2 + 10*math.sin(a)))
    pygame.draw.polygon(s, col, pts)
    pygame.draw.polygon(s, COL_CORE, pts, 2)
    # 字母
    font = pygame.font.SysFont("Arial", 14, bold=True)
    letter = {'R': 'P', 'S': 'S', 'B': 'B'}[kind]
    txt = font.render(letter, True, COL_CORE)
    s.blit(txt, txt.get_rect(center=(w//2, h//2)))
    return s.convert_alpha()

def make_bg(width, height):
    """渐变星空背景"""
    bg = pygame.Surface((width, height))
    # 渐变
    for y in range(height):
        t = y / height
        r = int(lerp(COL_BG_TOP[0], COL_BG_BOT[0], t))
        g = int(lerp(COL_BG_TOP[1], COL_BG_BOT[1], t))
        b = int(lerp(COL_BG_TOP[2], COL_BG_BOT[2], t))
        pygame.draw.line(bg, (r, g, b), (0, y), (width, y))
    return bg.convert()

# ══════════════════════════════════════════════════════════════
#  星空 (视差滚动)
# ══════════════════════════════════════════════════════════════
class Starfield:
    def __init__(self, count=120):
        self.layers = [
            [(random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(0.3, 0.8)) for _ in range(count//2)],
            [(random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(1.0, 1.8)) for _ in range(count//3)],
            [(random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(2.0, 3.5)) for _ in range(count//6)],
        ]
        self.tw = [random.uniform(0, 6.28) for _ in range(count)]

    def update(self, dt, speed_mult=1.0):
        for layer in self.layers:
            for i, (x, y, sp) in enumerate(layer):
                y += sp * 60 * dt * speed_mult
                if y > HEIGHT:
                    y = -2
                    x = random.uniform(0, WIDTH)
                layer[i] = (x, y, sp)

    def draw(self, surf):
        for li, layer in enumerate(self.layers):
            size = li + 1
            for x, y, sp in layer:
                b = 140 + int(80 * math.sin(pygame.time.get_ticks()*0.003 + sp*5))
                b = clamp(b, 80, 230)
                col = (b, b, min(255, b+20))
                if size == 1:
                    surf.set_at((int(x), int(y)), col)
                else:
                    pygame.draw.rect(surf, col, (int(x), int(y), size, size))

# ══════════════════════════════════════════════════════════════
#  粒子系统
# ══════════════════════════════════════════════════════════════
class Particle:
    __slots__ = ('x','y','vx','vy','life','max_life','color','size','grav')
    def __init__(self, x, y, vx, vy, life, color, size=3, grav=0.0):
        self.x=x; self.y=y; self.vx=vx; self.vy=vy
        self.life=life; self.max_life=life
        self.color=color; self.size=size; self.grav=grav

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += self.grav * dt
        self.vx *= 0.96
        self.vy *= 0.96
        self.life -= dt
        return self.life > 0

    def draw(self, surf):
        if self.life <= 0: return
        t = self.life / self.max_life
        a = clamp(int(255 * t), 0, 255)
        sz = max(1, int(self.size * t))
        col = (*self.color, a)
        tmp = pygame.Surface((sz*2, sz*2), pygame.SRCALPHA)
        pygame.draw.circle(tmp, col, (sz, sz), sz)
        surf.blit(tmp, (self.x-sz, self.y-sz))

class ParticleSystem:
    def __init__(self):
        self.parts = []

    def emit_burst(self, x, y, color, n=18, speed=180, size=4, life=0.5, grav=80):
        for _ in range(n):
            a = random.uniform(0, 6.283)
            sp = random.uniform(speed*0.3, speed)
            self.parts.append(Particle(x, y, math.cos(a)*sp, math.sin(a)*sp,
                                       random.uniform(life*0.5, life),
                                       color, size, grav))

    def emit_thrust(self, x, y, vx=0, vy=200):
        a = random.uniform(-0.4, 0.4) + math.pi/2
        sp = random.uniform(80, 160)
        self.parts.append(Particle(x, y,
                                   math.cos(a)*sp + vx*0.3,
                                   math.sin(a)*sp + vy*0.3,
                                   random.uniform(0.15, 0.35),
                                   COL_THRUST if random.random()<0.6 else (255,240,180),
                                   3, grav=0))

    def emit_spark(self, x, y, color, n=6):
        for _ in range(n):
            a = random.uniform(0, 6.283)
            sp = random.uniform(40, 120)
            self.parts.append(Particle(x, y, math.cos(a)*sp, math.sin(a)*sp,
                                       random.uniform(0.2, 0.4), color, 2, grav=0))

    def update(self, dt):
        self.parts = [p for p in self.parts if p.update(dt)]

    def draw(self, surf):
        for p in self.parts:
            p.draw(surf)

# ══════════════════════════════════════════════════════════════
#  实体基类
# ══════════════════════════════════════════════════════════════
class Entity:
    def __init__(self, x, y, w, h):
        self.x=x; self.y=y; self.w=w; self.h=h
        self.vx=0.0; self.vy=0.0
        self.alive = True
        self.hit_flash = 0.0

    @property
    def rect(self):
        return pygame.Rect(int(self.x-self.w/2), int(self.y-self.h/2), self.w, self.h)

    @property
    def cx(self): return self.x
    @property
    def cy(self): return self.y

    def hit(self, dmg=1):
        self.hit_flash = 0.12

    def update(self, dt, world):
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.hit_flash > 0:
            self.hit_flash -= dt

# ══════════════════════════════════════════════════════════════
#  子弹
# ══════════════════════════════════════════════════════════════
class Bullet(Entity):
    def __init__(self, x, y, vx, vy, dmg=1, friendly=True, color=None, size=(4,14)):
        super().__init__(x, y, size[0], size[1])
        self.vx=vx; self.vy=vy
        self.dmg=dmg; self.friendly=friendly
        self.color = color or (COL_BULLET_P if friendly else COL_BULLET_E)
        self.life = 3.0

    def update(self, dt, world):
        super().update(dt, world)
        self.life -= dt
        if self.life <= 0: self.alive = False
        if self.y < -30 or self.y > HEIGHT+30 or self.x < -30 or self.x > WIDTH+30:
            self.alive = False

    def draw(self, surf):
        col = self.color
        if self.hit_flash > 0:
            col = COL_CORE
        # 拖尾
        tail = pygame.Surface((self.w+2, 6), pygame.SRCALPHA)
        pygame.draw.rect(tail, (*col, 80), (0,0,self.w+2,6), border_radius=3)
        if self.friendly:
            surf.blit(tail, (self.x-self.w/2-1, self.y+2))
        else:
            surf.blit(tail, (self.x-self.w/2-1, self.y-8))
        pygame.draw.rect(surf, col, (self.x-self.w/2, self.y-self.h/2, self.w, self.h), border_radius=2)
        pygame.draw.rect(surf, COL_CORE, (self.x-self.w/4, self.y-self.h/2+2, self.w//2, self.h-4), border_radius=1)

# ══════════════════════════════════════════════════════════════
#  玩家
# ══════════════════════════════════════════════════════════════
class Player(Entity):
    def __init__(self, x, y):
        super().__init__(x, y, 40, 44)
        self.sprite = make_player_sprite()
        self.speed = 320
        self.fire_cd = 0.0
        self.fire_rate = 0.16      # 秒/发
        self.power = 1             # 1..4 火力等级
        self.shield = 0.0          # 护盾时间
        self.bombs = 2
        self.lives = 3
        self.invuln = 1.5          # 出生无敌
        self.dead_anim = 0.0
        self.thrust_t = 0.0
        self.kick = 0.0            # 后坐力偏移

    def update(self, dt, world):
        keys = world.keys
        slow = 0.5 if (keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]) else 1.0
        sp = self.speed * slow
        dx = (1 if keys[pygame.K_RIGHT] or keys[pygame.K_d] else 0) - (1 if keys[pygame.K_LEFT] or keys[pygame.K_a] else 0)
        dy = (1 if keys[pygame.K_DOWN] or keys[pygame.K_s] else 0) - (1 if keys[pygame.K_UP] or keys[pygame.K_w] else 0)
        if dx and dy:
            dx *= 0.7071; dy *= 0.7071
        self.vx = dx * sp
        self.vy = dy * sp
        super().update(dt, world)
        self.x = clamp(self.x, 22, WIDTH-22)
        self.y = clamp(self.y, 30, HEIGHT-20)

        # 死亡动画期间跳过所有状态计时与操作（修复：与复活计时器串行导致 2.2s 隐身）
        if self.dead_anim > 0:
            self.dead_anim -= dt
            return

        # 这些计时器只在存活时递减（修复：旧版 invuln 在死亡期间被消耗）
        if self.invuln > 0: self.invuln -= dt
        if self.shield > 0: self.shield -= dt
        if self.fire_cd > 0: self.fire_cd -= dt
        if self.kick > 0: self.kick = max(0, self.kick - dt*4)

        # 射击
        if keys[pygame.K_SPACE] and self.fire_cd <= 0:
            self.shoot(world)
            self.fire_cd = self.fire_rate
            self.kick = 0.5

        # 引擎拖尾粒子
        self.thrust_t += dt
        if self.thrust_t > 0.02:
            self.thrust_t = 0
            world.particles.emit_thrust(self.x-3, self.y+22, 0, -60)
            world.particles.emit_thrust(self.x+3, self.y+22, 0, -60)

    def shoot(self, world):
        # 火力等级决定弹幕
        p = self.power
        bx = self.x; by = self.y - 22 + self.kick*3
        if p == 1:
            world.bullets_p.append(Bullet(bx, by, 0, -560, 1))
        elif p == 2:
            world.bullets_p.append(Bullet(bx-8, by, 0, -560, 1))
            world.bullets_p.append(Bullet(bx+8, by, 0, -560, 1))
        elif p == 3:
            world.bullets_p.append(Bullet(bx, by, 0, -580, 1))
            world.bullets_p.append(Bullet(bx-10, by+4, -60, -540, 1))
            world.bullets_p.append(Bullet(bx+10, by+4, 60, -540, 1))
        else:  # 4
            world.bullets_p.append(Bullet(bx-6, by, 0, -600, 2, color=(120,255,180)))
            world.bullets_p.append(Bullet(bx+6, by, 0, -600, 2, color=(120,255,180)))
            world.bullets_p.append(Bullet(bx-14, by+4, -100, -520, 1))
            world.bullets_p.append(Bullet(bx+14, by+4, 100, -520, 1))
        world.audio.play('shoot')

    def take_hit(self, world):
        if self.invuln > 0 or self.dead_anim > 0:
            return False
        if self.shield > 0:
            self.shield = 0
            world.shake(6)
            world.particles.emit_burst(self.x, self.y, COL_SHIELD, 24, 220, life=0.5)
            world.audio.play('shield')
            self.invuln = 0.6
            return False
        self.lives -= 1
        self.dead_anim = 1.0
        world.shake(14)
        world.particles.emit_burst(self.x, self.y, COL_PLAYER, 40, 280, life=0.9, size=5)
        world.particles.emit_burst(self.x, self.y, COL_THRUST, 24, 200, life=0.7)
        world.audio.play('death')
        if self.lives <= 0:
            world.game_over()
        else:
            # 复活保护 + 死亡惩罚（修复：复活无无敌、火力不清零）
            self.invuln = 2.5
            self.power = max(1, self.power - 1)
        return True

    def use_bomb(self, world):
        if self.bombs <= 0 or self.dead_anim > 0: return
        self.bombs -= 1
        world.bomb_flash = 0.6
        world.shake(20)
        world.audio.play('bomb')
        # 清屏: 摧毁所有敌机子弹 + 伤害所有敌机
        world.bullets_e.clear()
        for e in world.enemies:
            if isinstance(e, Boss):
                e.hit(8, world)
            else:
                e.hp = 0
                e.die(world)
        world.particles.emit_burst(WIDTH/2, HEIGHT/2, (255,255,255), 60, 500, life=1.0, size=6)

    def draw(self, surf):
        if self.dead_anim > 0: return
        # 闪烁(无敌)
        if self.invuln > 0 and int(self.invuln*20) % 2 == 0:
            return
        r = self.sprite.get_rect(center=(int(self.x), int(self.y)))
        surf.blit(self.sprite, r)
        # 护盾环
        if self.shield > 0:
            a = clamp(int(120 + 80*math.sin(pygame.time.get_ticks()*0.02)), 60, 220)
            tmp = pygame.Surface((60,60), pygame.SRCALPHA)
            pygame.draw.circle(tmp, (*COL_SHIELD, a), (30,30), 28, 2)
            surf.blit(tmp, (self.x-30, self.y-30))

# ══════════════════════════════════════════════════════════════
#  敌机
# ══════════════════════════════════════════════════════════════
class Enemy(Entity):
    KIND_CFG = {
        'A': {'hp':1, 'score':100, 'speed':140, 'fire':0.0,  'color':COL_ENEMY_A},
        'B': {'hp':3, 'score':250, 'speed':90,  'fire':1.6,  'color':COL_ENEMY_B},
        'C': {'hp':6, 'score':500, 'speed':60,  'fire':1.2,  'color':COL_ENEMY_C},
    }
    def __init__(self, x, y, kind='A', pattern='straight'):
        cfg = self.KIND_CFG[kind]
        super().__init__(x, y, {'A':32,'B':40,'C':52}[kind], {'A':30,'B':38,'C':46}[kind])
        self.kind = kind
        self.hp = cfg['hp']; self.max_hp = cfg['hp']
        self.score = cfg['score']
        self.color = cfg['color']
        self.fire_t = random.uniform(0.5, cfg['fire']) if cfg['fire']>0 else 0
        self.fire_cd = cfg['fire']
        self.base_x = x; self.t = 0.0
        self.pattern = pattern
        self.vy = cfg['speed']
        self.sprite = make_enemy_sprite(kind)

    def update(self, dt, world):
        self.t += dt
        if self.pattern == 'straight':
            self.vx = 0
        elif self.pattern == 'sine':
            self.vx = math.sin(self.t*2.0) * 140
            self.x = self.base_x + math.sin(self.t*2.0)*60
        elif self.pattern == 'dive':
            self.vx = math.sin(self.t*1.5)*80
        self.vy = self.KIND_CFG[self.kind]['speed'] * (1.2 if self.pattern=='dive' else 1.0)
        super().update(dt, world)
        # 开火
        if self.fire_cd > 0:
            self.fire_t -= dt
            if self.fire_t <= 0 and self.y < HEIGHT-100 and self.y > 20:
                self.fire(world)
                self.fire_t = self.fire_cd
        if self.y > HEIGHT + 40:
            self.alive = False

    def fire(self, world):
        if self.kind == 'B':
            # 双发
            world.bullets_e.append(Bullet(self.x-8, self.y+12, 0, 240, 1, friendly=False, color=COL_BULLET_E))
            world.bullets_e.append(Bullet(self.x+8, self.y+12, 0, 240, 1, friendly=False, color=COL_BULLET_E))
        elif self.kind == 'C':
            # 散射3发
            for ang in (-0.3, 0, 0.3):
                world.bullets_e.append(Bullet(self.x, self.y+14, math.sin(ang)*220, math.cos(ang)*220, 1, friendly=False, color=COL_BULLET_E))
        world.audio.play('eshoot')

    def hit(self, dmg=1, world=None):
        self.hp -= dmg
        super().hit()
        if world:
            world.particles.emit_spark(self.x, self.y, self.color, 4)
        if self.hp <= 0:
            self.die(world)
            return True
        return False

    def die(self, world):
        if not self.alive: return
        self.alive = False
        n = {'A':16,'B':24,'C':34}[self.kind]
        world.particles.emit_burst(self.x, self.y, self.color, n, 200, life=0.6, size=4)
        world.particles.emit_burst(self.x, self.y, COL_THRUST, n//2, 140, life=0.5)
        world.shake({'A':3,'B':5,'C':8}[self.kind])
        world.add_score(self.score)
        world.audio.play('boom')
        # 掉落道具
        drop_chance = {'A':0.04,'B':0.15,'C':0.30}[self.kind]
        if random.random() < drop_chance:
            kind = random.choices(['R','S','B'], weights=[5,3,2])[0]
            world.powerups.append(PowerUp(self.x, self.y, kind))

    def draw(self, surf):
        # 翻转(敌机朝下)
        spr = pygame.transform.flip(self.sprite, False, True)
        if self.hit_flash > 0:
            spr = spr.copy()
            spr.fill((255,255,255,0), special_flags=pygame.BLEND_RGBA_ADD)
        r = spr.get_rect(center=(int(self.x), int(self.y)))
        surf.blit(spr, r)
        # 血条 (B/C)
        if self.kind != 'A' and self.hp < self.max_hp:
            bw = self.w
            r1 = pygame.Rect(self.x-bw/2, self.y-self.h/2-8, bw, 3)
            r2 = pygame.Rect(self.x-bw/2, self.y-self.h/2-8, bw*self.hp/self.max_hp, 3)
            pygame.draw.rect(surf, (60,0,0), r1)
            pygame.draw.rect(surf, self.color, r2)

# ══════════════════════════════════════════════════════════════
#  Boss
# ══════════════════════════════════════════════════════════════
class Boss(Entity):
    def __init__(self, level):
        super().__init__(WIDTH/2, -80, 160, 110)
        self.sprite = make_boss_sprite()
        self.hp = 120 + level*40
        self.max_hp = self.hp
        self.t = 0.0
        self.phase = 0     # 0=入场 1=战斗
        self.fire_t = 1.5
        self.entered = False
        self.level = level

    def update(self, dt, world):
        self.t += dt
        if self.phase == 0:
            self.y += 60*dt
            if self.y >= 90:
                self.y = 90; self.phase = 1
        else:
            # 8字运动
            self.x = WIDTH/2 + math.sin(self.t*0.8)*140
            self.y = 90 + math.sin(self.t*1.6)*30
        super().update(dt, world)  # super().update() 已负责 hit_flash 递减
        # 开火
        if self.phase == 1:
            self.fire_t -= dt
            if self.fire_t <= 0:
                self.attack(world)
                self.fire_t = max(0.6, 1.6 - self.level*0.1)

    def attack(self, world):
        # 阶段性攻击
        r = self.t % 4.0
        if r < 1.0:
            # 扇形弹幕
            for i in range(7):
                ang = math.pi/2 + (i-3)*0.18
                world.bullets_e.append(Bullet(self.x, self.y+30, math.cos(ang)*220, math.sin(ang)*220, 1, friendly=False, color=COL_BULLET_E))
        elif r < 2.0:
            # 瞄准玩家
            if world.player:
                dx = world.player.x - self.x; dy = world.player.y - self.y
                l = math.hypot(dx,dy) or 1
                for off in (-12, 0, 12):
                    world.bullets_e.append(Bullet(self.x+off, self.y+30, dx/l*260, dy/l*260, 1, friendly=False, color=COL_BULLET_E))
        else:
            # 环形
            n = 16
            for i in range(n):
                ang = i*6.283/n + self.t
                world.bullets_e.append(Bullet(self.x, self.y, math.cos(ang)*180, math.sin(ang)*180, 1, friendly=False, color=COL_BULLET_E, size=(5,5)))
        world.audio.play('eshoot')

    def hit(self, dmg=1, world=None):
        self.hp -= dmg
        super().hit()
        if world:
            world.particles.emit_spark(self.x + random.uniform(-40,40), self.y, COL_BOSS, 3)
        if self.hp <= 0:
            self.die(world)
            return True
        return False

    def die(self, world):
        self.alive = False
        # 大爆炸序列
        for _ in range(6):
            world.particles.emit_burst(self.x+random.uniform(-40,40), self.y+random.uniform(-30,30),
                                       random.choice([COL_BOSS, COL_THRUST, (255,255,255)]),
                                       30, 320, life=1.0, size=6)
        world.shake(30)
        world.add_score(5000 + self.level*1000)
        world.audio.play('bomb')
        world.boss_defeated()
        # 必掉道具
        for k in ['R','S','B']:
            world.powerups.append(PowerUp(self.x+random.uniform(-30,30), self.y, k))

    def draw(self, surf):
        spr = self.sprite
        if self.hit_flash > 0:
            spr = spr.copy()
            spr.fill((120,120,120,0), special_flags=pygame.BLEND_RGBA_ADD)
        r = spr.get_rect(center=(int(self.x), int(self.y)))
        surf.blit(spr, r)
        # 血条(顶部)
        bw = WIDTH - 80
        bx = 40; by = 18
        pygame.draw.rect(surf, (40,0,0), (bx-2, by-2, bw+4, 12))
        pygame.draw.rect(surf, (80,20,20), (bx, by, bw, 8))
        pygame.draw.rect(surf, COL_BOSS, (bx, by, bw*self.hp/self.max_hp, 8))
        pygame.draw.rect(surf, COL_CORE, (bx, by, bw*self.hp/self.max_hp, 2))

# ══════════════════════════════════════════════════════════════
#  道具
# ══════════════════════════════════════════════════════════════
class PowerUp(Entity):
    def __init__(self, x, y, kind):
        super().__init__(x, y, 26, 26)
        self.kind = kind
        self.vy = 100
        self.t = 0
        self.sprite = make_powerup_sprite(kind)
        self.color = {'R':COL_POWER_R,'S':COL_POWER_S,'B':COL_POWER_B}[kind]

    def update(self, dt, world):
        self.t += dt
        self.x += math.sin(self.t*3)*30*dt
        self.y += self.vy*dt
        if self.y > HEIGHT+30:
            self.alive = False

    def apply(self, player, world):
        if self.kind == 'R':
            player.power = min(4, player.power+1)
            world.flash_msg("POWER UP!", COL_POWER_R)
        elif self.kind == 'S':
            player.shield = 8.0
            world.flash_msg("SHIELD!", COL_POWER_S)
        elif self.kind == 'B':
            player.bombs = min(5, player.bombs+1)
            world.flash_msg("BOMB+1", COL_POWER_B)
        world.audio.play('power')
        world.particles.emit_burst(self.x, self.y, self.color, 16, 160, life=0.4)

    def draw(self, surf):
        # 旋转效果
        rot = pygame.transform.rotate(self.sprite, math.degrees(self.t*1.5))
        r = rot.get_rect(center=(int(self.x), int(self.y)))
        surf.blit(rot, r)

# ══════════════════════════════════════════════════════════════
#  音效 (numpy 合成)
# ══════════════════════════════════════════════════════════════
class Audio:
    def __init__(self):
        self.enabled = True
        self.muted = False
        self.sounds = {}
        try:
            # mixer 已在模块顶层 pre_init 并由 pygame.init() 初始化（22050Hz）
            self._build()
        except Exception:
            self.enabled = False

    def _make(self, samples):
        samples = np.clip(samples, -1, 1)
        stereo = np.column_stack([samples, samples])
        return pygame.sndarray.make_sound((stereo*32767).astype(np.int16))

    def _build(self):
        sr = 22050
        # shoot
        t = np.linspace(0, 0.08, int(sr*0.08))
        env = np.exp(-t*30)
        self.sounds['shoot'] = self._make(0.25*env*np.sin(2*np.pi*880*t) + 0.1*env*np.random.randn(len(t)))
        # eshoot
        t = np.linspace(0, 0.12, int(sr*0.12))
        env = np.exp(-t*15)
        self.sounds['eshoot'] = self._make(0.2*env*np.sin(2*np.pi*(300-1500*t)*t))
        # boom
        t = np.linspace(0, 0.4, int(sr*0.4))
        env = np.exp(-t*6)
        self.sounds['boom'] = self._make(0.45*env*np.random.randn(len(t)) + 0.2*env*np.sin(2*np.pi*80*t))
        # death
        t = np.linspace(0, 0.7, int(sr*0.7))
        env = np.exp(-t*3)
        self.sounds['death'] = self._make(0.5*env*np.sin(2*np.pi*(400-300*t)*t) + 0.3*env*np.random.randn(len(t)))
        # power
        t = np.linspace(0, 0.3, int(sr*0.3))
        env = np.exp(-t*5)
        f = 400 + 1200*t
        self.sounds['power'] = self._make(0.3*env*np.sin(2*np.pi*f*t))
        # shield
        t = np.linspace(0, 0.25, int(sr*0.25))
        env = np.exp(-t*6)
        self.sounds['shield'] = self._make(0.3*env*np.sin(2*np.pi*600*t) + 0.15*env*np.sin(2*np.pi*900*t))
        # bomb
        t = np.linspace(0, 0.8, int(sr*0.8))
        env = np.exp(-t*3)
        self.sounds['bomb'] = self._make(0.5*env*np.random.randn(len(t)) + 0.3*env*np.sin(2*np.pi*(60-40*t)*t))

    def play(self, name):
        if not self.enabled or self.muted: return
        s = self.sounds.get(name)
        if s: s.play()

# ══════════════════════════════════════════════════════════════
#  World (游戏世界/状态)
# ══════════════════════════════════════════════════════════════
class World:
    def __init__(self):
        self.keys = pygame.key.get_pressed()
        self.player = None
        self.enemies = []
        self.bullets_p = []
        self.bullets_e = []
        self.powerups = []
        self.particles = ParticleSystem()
        self.starfield = Starfield(140)
        self.audio = Audio()
        self.score = 0
        self.high_score = self._load_hi()
        self.level = 1
        self.wave_t = 0.0
        self.wave_idx = 0
        self.spawn_buf = []
        self.shake_amt = 0.0
        self.shake_t = 0.0
        self.bomb_flash = 0.0
        self.flash_msg_t = 0.0
        self.flash_msg_txt = ""
        self.flash_msg_col = COL_TEXT
        self.state = 'menu'    # menu / playing / paused / gameover / levelup
        self.boss = None
        self.boss_pending = False
        self.boss_level_interval = 3   # 每3关一个boss
        self.level_kill_target = 18
        self.level_kills = 0
        self.levelup_t = 0.0
        self.menu_t = 0.0
        self.gameover_t = 0.0

    def _load_hi(self):
        try:
            with open(HS_FILE,'r') as f:
                return int(f.read().strip() or 0)
        except Exception:
            return 0

    def _save_hi(self):
        try:
            with open(HS_FILE,'w') as f:
                f.write(str(self.high_score))
        except Exception:
            pass

    def reset(self):
        self.player = Player(WIDTH/2, HEIGHT-90)
        self.enemies.clear(); self.bullets_p.clear(); self.bullets_e.clear()
        self.powerups.clear(); self.particles.parts.clear()
        self.score = 0; self.level = 1
        self.wave_t = 0; self.wave_idx = 0
        self.spawn_buf = self._gen_wave(self.level)
        self.shake_amt = 0; self.bomb_flash = 0
        self.boss = None; self.boss_pending = False
        self.level_kills = 0
        self.levelup_t = 0

    def _gen_wave(self, lvl):
        """生成一波敌人队列 [(delay, kind, x, pattern), ...]"""
        buf = []
        t = 0.0
        n = 12 + lvl*3
        for i in range(n):
            kind = random.choices(['A','B','C'], weights=[max(0.5, 7-max(lvl,0)*0.3), 3, 1+lvl*0.2])[0]
            x = random.uniform(50, WIDTH-50)
            pat = random.choice(['straight','sine','dive'] if kind=='A' else ['straight','sine'])
            t += random.uniform(0.4, 0.9)
            buf.append((t, kind, x, pat))
        return buf

    def add_score(self, s):
        self.score += s
        if self.score > self.high_score:
            self.high_score = self.score
            # 仅在 game_over 时落盘，避免每次击杀都写文件

    def shake(self, amt):
        self.shake_amt = min(20, max(self.shake_amt, amt))
        self.shake_t = 0.25

    def flash_msg(self, txt, col):
        self.flash_msg_txt = txt
        self.flash_msg_col = col
        self.flash_msg_t = 1.5

    def game_over(self):
        self.state = 'gameover'
        self.gameover_t = 0
        self._save_hi()

    def boss_defeated(self):
        self.boss = None
        self.boss_pending = False    # 修复：boss_pending 必须复位，否则刷怪分支永久关闭
        self.wave_t = 0.0            # 修复：wave_t 重置，避免一帧涌出整波敌人
        self.level += 1
        self.level_kills = 0
        self.spawn_buf = self._gen_wave(self.level)
        self.flash_msg(f"BOSS DOWN! → LEVEL {self.level}", COL_HUD)

    def update(self, dt):
        self.keys = pygame.key.get_pressed()
        self.starfield.update(dt, 1.0 + self.level*0.05)

        if self.state == 'menu':
            self.menu_t += dt
            return
        if self.state == 'paused':
            return
        if self.state == 'gameover':
            self.gameover_t += dt
            self.particles.update(dt)
            return
        if self.state == 'levelup':
            self.levelup_t -= dt
            if self.levelup_t <= 0:
                self.state = 'playing'
            return

        # 玩家
        if self.player:
            self.player.update(dt, self)

        # 敌机生成
        if not self.boss and not self.boss_pending:
            self.wave_t += dt
            while self.spawn_buf and self.spawn_buf[0][0] <= self.wave_t:
                _, kind, x, pat = self.spawn_buf.pop(0)
                self.enemies.append(Enemy(x, -30, kind, pat))
            # 波次完成 → 判断是否进入boss关
            if not self.spawn_buf and not self.enemies:
                if self.level % self.boss_level_interval == 0 and not self.boss:
                    self.boss_pending = True
                    self.boss = Boss(self.level)
                    self.enemies.append(self.boss)
                    self.flash_msg("WARNING! BOSS!", COL_DANGER)
                else:
                    self.level += 1
                    self.level_kills = 0
                    self.spawn_buf = self._gen_wave(self.level)
                    self.wave_t = 0
                    self.flash_msg(f"LEVEL {self.level}", COL_HUD)

        # 更新实体
        for e in self.enemies:
            e.update(dt, self)
        for b in self.bullets_p:
            b.update(dt, self)
        for b in self.bullets_e:
            b.update(dt, self)
        for p in self.powerups:
            p.update(dt, self)
        self.particles.update(dt)

        # 碰撞: 玩家子弹 vs 敌机
        for b in self.bullets_p:
            if not b.alive: continue
            for e in self.enemies:
                if not e.alive: continue
                if b.rect.colliderect(e.rect):
                    e.hit(b.dmg, self)
                    b.alive = False
                    self.level_kills += 1
                    break

        # 碰撞: 敌机子弹 vs 玩家
        if self.player and self.player.dead_anim <= 0:
            pr = self.player.rect
            for b in self.bullets_e:
                if not b.alive: continue
                if b.rect.colliderect(pr):
                    self.player.take_hit(self)
                    b.alive = False
                    break
            # 敌机撞击玩家
            for e in self.enemies:
                if not e.alive: continue
                if e.rect.colliderect(pr):
                    if self.player.take_hit(self):
                        if not isinstance(e, Boss):
                            e.alive = False   # 修复：神风撞击无分数无掉落
                    break

        # 道具拾取
        if self.player and self.player.dead_anim <= 0:
            pr = self.player.rect
            for p in self.powerups:
                if not p.alive: continue
                if p.rect.colliderect(pr):
                    p.apply(self.player, self)
                    p.alive = False

        # 清理
        self.enemies = [e for e in self.enemies if e.alive]
        self.bullets_p = [b for b in self.bullets_p if b.alive]
        self.bullets_e = [b for b in self.bullets_e if b.alive]
        self.powerups = [p for p in self.powerups if p.alive]

        # 震动衰减
        if self.shake_t > 0:
            self.shake_t -= dt
            self.shake_amt *= 0.90
            if self.shake_t <= 0:
                self.shake_amt = 0
        if self.bomb_flash > 0:
            self.bomb_flash -= dt
        if self.flash_msg_t > 0:
            self.flash_msg_t -= dt

    def get_shake_offset(self):
        if self.shake_amt <= 0.1: return 0, 0
        return (random.uniform(-1,1)*self.shake_amt, random.uniform(-1,1)*self.shake_amt)

# ══════════════════════════════════════════════════════════════
#  Game (主控)
# ══════════════════════════════════════════════════════════════
class Game:
    def __init__(self):
        pygame.init()
        flags = pygame.SCALED
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), flags, vsync=1)
        pygame.display.set_caption(TITLE)
        self.clock = pygame.time.Clock()
        self.world = World()
        self.bg = make_bg(WIDTH, HEIGHT)
        # 字体：自动选择含 CJK 字形的系统字体（macOS 用 PingFang SC 等）
        global ACTIVE_FONT
        ACTIVE_FONT = pick_cjk_font() or "Arial,Helvetica"
        self.font_big   = pygame.font.SysFont(ACTIVE_FONT, 56, bold=True)
        self.font_mid   = pygame.font.SysFont(ACTIVE_FONT, 28, bold=True)
        self.font_sm    = pygame.font.SysFont(ACTIVE_FONT, 18, bold=True)
        self.font_xs    = pygame.font.SysFont(ACTIVE_FONT, 14)
        # 预渲染logo
        self.title_surf = self._make_title()
        self.running = True

    def _make_title(self):
        s = self.font_big.render("SKY RAIDERS", True, COL_HUD)
        # 描边
        out = pygame.Surface((s.get_width()+8, s.get_height()+8), pygame.SRCALPHA)
        for dx in (-2,0,2):
            for dy in (-2,0,2):
                if dx or dy:
                    out.blit(self.font_big.render("SKY RAIDERS", True, (20,60,120)), (4+dx, 4+dy))
        out.blit(s, (4,4))
        return out.convert_alpha()

    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS)/1000.0, 1/30)
            self.handle_events()
            self.world.update(dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()

    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.running = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    if self.world.state == 'playing':
                        self.world.state = 'paused'
                    elif self.world.state == 'paused':
                        self.world.state = 'playing'
                    elif self.world.state == 'menu':
                        self.running = False
                    elif self.world.state == 'gameover':
                        self.world.state = 'menu'
                elif e.key == pygame.K_p:
                    if self.world.state == 'playing':
                        self.world.state = 'paused'
                    elif self.world.state == 'paused':
                        self.world.state = 'playing'
                elif e.key == pygame.K_RETURN or e.key == pygame.K_SPACE:
                    if self.world.state == 'menu':
                        self.world.reset()
                        self.world.state = 'playing'
                    elif self.world.state == 'gameover' and self.world.gameover_t > 0.8:
                        self.world.reset()
                        self.world.state = 'playing'
                elif e.key == pygame.K_r:
                    if self.world.state in ('gameover','paused'):
                        self.world.reset()
                        self.world.state = 'playing'
                elif e.key == pygame.K_b:
                    if self.world.state == 'playing' and self.world.player:
                        self.world.player.use_bomb(self.world)
                elif e.key == pygame.K_m:
                    self.world.audio.muted = not self.world.audio.muted

    def draw(self):
        w = self.world
        ox, oy = w.get_shake_offset()
        # 背景
        self.screen.blit(self.bg, (ox*0.3, oy*0.3))
        w.starfield.draw(self.screen)

        if w.state == 'menu':
            self.draw_menu()
            return

        # 平移绘制游戏内容
        game_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        # 道具
        for p in w.powerups:
            p.draw(game_surf)
        # 敌机
        for e in w.enemies:
            e.draw(game_surf)
        # 玩家
        if w.player:
            w.player.draw(game_surf)
        # 子弹
        for b in w.bullets_p:
            b.draw(game_surf)
        for b in w.bullets_e:
            b.draw(game_surf)
        # 粒子
        w.particles.draw(game_surf)
        self.screen.blit(game_surf, (ox, oy))

        # 炸弹闪光
        if w.bomb_flash > 0:
            a = int(180 * (w.bomb_flash/0.6))
            flash = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            flash.fill((255,255,255,a))
            self.screen.blit(flash, (0,0))

        # HUD
        self.draw_hud()

        # Flash消息
        if w.flash_msg_t > 0:
            self.draw_flash_msg()

        if w.state == 'paused':
            self.draw_overlay("PAUSED", "P / Esc \u7ee7\u7eed  |  R \u91cd\u65b0\u5f00\u59cb")
        elif w.state == 'gameover':
            self.draw_gameover()

    def draw_menu(self):
        w = self.world
        # 标题
        ts = self.title_surf
        bob = math.sin(w.menu_t*1.5)*6
        self.screen.blit(ts, ((WIDTH-ts.get_width())//2, 150+bob))
        # 副标题
        sub = self.font_mid.render("\u6253 \u98de \u673a", True, COL_TEXT)
        self.screen.blit(sub, ((WIDTH-sub.get_width())//2, 220+bob))
        # 提示
        if int(w.menu_t*1.5) % 2 == 0:
            t = self.font_mid.render("PRESS  SPACE  TO  START", True, COL_THRUST)
            self.screen.blit(t, ((WIDTH-t.get_width())//2, 360))
        # 操作说明
        lines = [
            "\u2190 \u2192 \u2191 \u2193  /  W A S D    \u79fb\u52a8",
            "SPACE    \u5c04\u51fb",
            "B        \u70b8\u5f39(\u6e05\u5c4f)",
            "SHIFT    \u7cbe\u786e\u79fb\u52a8",
            "P / ESC  \u6682\u505c",
            "M        \u9759\u97f3",
        ]
        y = 440
        for ln in lines:
            t = self.font_sm.render(ln, True, COL_TEXT_DIM)
            self.screen.blit(t, ((WIDTH-t.get_width())//2, y))
            y += 24
        # 高分
        hs = self.font_sm.render(f"HIGH SCORE: {w.high_score:06d}", True, COL_HUD)
        self.screen.blit(hs, ((WIDTH-hs.get_width())//2, HEIGHT-50))

    def draw_hud(self):
        w = self.world
        p = w.player
        # 分数
        s = self.font_mid.render(f"{w.score:06d}", True, COL_TEXT)
        self.screen.blit(s, (16, 8))
        hs = self.font_xs.render(f"HI {w.high_score:06d}", True, COL_TEXT_DIM)
        self.screen.blit(hs, (16, 40))
        # 关卡
        lv = self.font_sm.render(f"LV {w.level}", True, COL_HUD)
        self.screen.blit(lv, (WIDTH-lv.get_width()-16, 12))
        # 生命
        if p:
            for i in range(p.lives):
                pygame.draw.polygon(self.screen, COL_PLAYER,
                    [(WIDTH-20-i*22, 42), (WIDTH-30-i*22, 56), (WIDTH-10-i*22, 56)])
            # 火力等级
            dot = '\u25cf'
            pw = self.font_xs.render(f"PWR {dot*p.power}", True, COL_POWER_R)
            self.screen.blit(pw, (WIDTH-110, 60))
            # 炸弹
            bm = self.font_xs.render(f"BMB {p.bombs}", True, COL_POWER_B)
            self.screen.blit(bm, (WIDTH-110, 76))
            # 护盾
            if p.shield > 0:
                st = self.font_xs.render(f"SHD {p.shield:.1f}s", True, COL_SHIELD)
                self.screen.blit(st, (16, 60))

    def draw_flash_msg(self):
        w = self.world
        t = w.flash_msg_t / 1.5
        a = int(255 * ease_out_cubic(min(1, t*2)) if t > 0.5 else int(255*t*2))
        a = clamp(a, 0, 255)
        scale = 1.0 + (1-t)*0.3
        s = self.font_big.render(w.flash_msg_txt, True, w.flash_msg_col)
        sw = int(s.get_width()*scale); sh = int(s.get_height()*scale)
        s2 = pygame.transform.smoothscale(s, (sw, sh))
        s2.set_alpha(a)
        self.screen.blit(s2, ((WIDTH-sw)//2, HEIGHT//2-60))

    def draw_overlay(self, title, sub):
        ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        ov.fill((0,0,0,140))
        self.screen.blit(ov, (0,0))
        t = self.font_big.render(title, True, COL_TEXT)
        self.screen.blit(t, ((WIDTH-t.get_width())//2, HEIGHT//2-60))
        s = self.font_sm.render(sub, True, COL_TEXT_DIM)
        self.screen.blit(s, ((WIDTH-s.get_width())//2, HEIGHT//2+10))

    def draw_gameover(self):
        w = self.world
        a = clamp(int(w.gameover_t*255), 0, 200)
        ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        ov.fill((0,0,0,a))
        self.screen.blit(ov, (0,0))
        if w.gameover_t > 0.4:
            t = self.font_big.render("GAME OVER", True, COL_DANGER)
            yoff = max(0, (1-min(1,(w.gameover_t-0.4)*3))*40)
            self.screen.blit(t, ((WIDTH-t.get_width())//2, HEIGHT//2-80-yoff))
        if w.gameover_t > 0.8:
            sc = self.font_mid.render(f"SCORE  {w.score:06d}", True, COL_TEXT)
            self.screen.blit(sc, ((WIDTH-sc.get_width())//2, HEIGHT//2-10))
            hi = self.font_sm.render(f"HIGH SCORE  {w.high_score:06d}", True, COL_HUD)
            self.screen.blit(hi, ((WIDTH-hi.get_width())//2, HEIGHT//2+30))
            if int(w.gameover_t*2) % 2 == 0:
                r = self.font_sm.render("R / SPACE  \u91cd\u65b0\u5f00\u59cb    ESC  \u9000\u51fa", True, COL_THRUST)
                self.screen.blit(r, ((WIDTH-r.get_width())//2, HEIGHT//2+80))

# ══════════════════════════════════════════════════════════════
#  Main
# ══════════════════════════════════════════════════════════════
def main():
    g = Game()
    try:
        g.run()
    except KeyboardInterrupt:
        pass
    finally:
        pygame.quit()

if __name__ == "__main__":
    main()
