#!/usr/bin/env python3
"""隔离会话验证反引号原样上屏，以及内部中英文切换提示。"""
from dbus_test_client import Client, bus, controller, pump

client = Client('wetype-mode-feedback')
messages = []


def ui(preedit, cursor, aux_up, aux_down, *rest):
    messages.append(''.join(str(part[0]) for part in aux_up))


bus.add_signal_receiver(ui, dbus_interface='org.fcitx.Fcitx.InputContext1',
                        signal_name='UpdateClientSideUI', path=client.path)
client.focus()

# 默认中文标点下，独立反引号和组词后的反引号都保留 ASCII。
client.commits.clear()
client.press('`')
assert client.commits == ['`'], client.commits
client.commits.clear()
client.type('nihao')
client.press('`')
assert client.commits == ['你好`'], client.commits
print('PASS 中文模式反引号原样上屏，组词仍上屏当前候选', flush=True)

for label in ('英', '中'):
    messages.clear()
    client.commits.clear()
    client.press(0xFFE2)
    client.press(0xFFE2, states=1, release=True)
    assert label in messages, messages
    assert str(controller.CurrentInputMethod()) == 'wetype-im'
    pump(1.1)
    assert messages[-1] == '', messages
    assert not client.commits, client.commits
    if label == '英':
        client.commits.clear()
        assert not client.press('`') and not client.commits
        assert not client.press('n') and not client.candidates
    else:
        client.type('nihao')
        assert any('你好' in text for _, text in client.candidates)
        client.press('esc')
print('PASS 右 Shift 双向显示中英提示并自动消失，始终保留微信输入法', flush=True)
