#!/usr/bin/env python3
"""私有会话中验证只有右 Shift 轻按切换中英文，组合键仍正常。"""
from dbus_test_client import Client, controller

LEFT, RIGHT = 0xFFE1, 0xFFE2
client = Client('wetype-right-shift')
client.focus()


def tap(symbol):
    client.press(symbol)
    client.press(symbol, states=1, release=True)


def chinese():
    client.type('nihao')
    assert any('你好' in text for _, text in client.candidates), client.candidates
    client.press('esc')
    assert str(controller.CurrentInputMethod()) == 'wetype-im'


def english():
    assert not client.press('n'), '英文模式应直接交给应用处理'
    assert not client.candidates, client.candidates
    assert str(controller.CurrentInputMethod()) == 'wetype-im'


chinese()
tap(LEFT)
chinese()
print('PASS 左 Shift 不切换中文模式', flush=True)
tap(RIGHT)
english()
tap(LEFT)
english()
tap(RIGHT)
chinese()
print('PASS 右 Shift 双向切换，左 Shift 不切换英文模式', flush=True)

for symbol in (LEFT, RIGHT):
    client.press(symbol)
    client.press('A', states=1)
    client.press(symbol, states=1, release=True)
    client.press('esc')
    chinese()
print('PASS 左右 Shift 输入大写字母不触发切换', flush=True)
