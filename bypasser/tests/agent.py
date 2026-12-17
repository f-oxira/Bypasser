"""Run with pinned dbus-next wheel on PYTHONPATH; no system bus needed."""
import asyncio
from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest.mock import patch
from dbus_next import Message, MessageType, Variant

pair = runpy.run_path(str(Path(__file__).resolve().parents[1]/'root/usr/lib/bypasser/bluetooth.py'))['pair']
address = '01:23:45:67:89:AB'
device = '/org/bluez/hci0/dev_01_23_45_67_89_AB'


class Bus:
    closed = False

    async def connect(self):
        return self

    def add_message_handler(self, handler):
        self.handler = handler

    async def call(self, message):
        data = []
        if message.member == 'GetNameOwner':
            data = [':1.5']
        elif message.member == 'GetManagedObjects':
            data = [{device: {'org.bluez.Device1': {'Address': Variant('s', address)}}}]
        elif message.member == 'RegisterAgent':
            assert message.body == ['/org/bypasser/Agent', 'KeyboardDisplay']
        elif message.member == 'Pair':
            assert message.path == device
            request = Message(path='/org/bypasser/Agent', interface='org.bluez.Agent1',
                              member='RequestConfirmation', signature='ou', body=[device, 42],
                              sender=':1.6', serial=1)
            assert self.handler(request) is None
            request.sender = ':1.5'
            assert self.handler(request).message_type == MessageType.METHOD_RETURN
            request.member = 'RequestPasskey'
            request.body = [device]
            request.signature = 'o'
            assert self.handler(request).body == [42]
            request.member = 'RequestPinCode'
            assert self.handler(request).body == ['0123']
            request.body[0] = '/other'
            assert self.handler(request).message_type == MessageType.ERROR
        else:
            raise AssertionError(message.member)
        return SimpleNamespace(message_type=MessageType.METHOD_RETURN, body=data)

    def disconnect(self):
        self.closed = True


bus = Bus()
with patch.dict('os.environ', DBUS_SYSTEM_BUS_ADDRESS='unix:path=/unused'), \
        patch('dbus_next.aio.MessageBus', return_value=bus), \
        patch.dict(pair.__globals__, panel=lambda title,*args: {'Compare codes':'y','Passkey':'000042','PIN code':'0123'}[title]):
    asyncio.run(pair(address))
    assert bus.closed
print('Mock BlueZ registration, sender and device checks passed.')
