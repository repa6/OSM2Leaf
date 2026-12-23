# Testing in the emulator

[Polski](../pl/emulator.md) · [← README](../../../README.en.md)

Every patch and program is first tested in
[leaf-hu-emulator](https://github.com/neutrinus/leaf-hu-emulator) (QEMU with a model of the Clarion QY7
head unit, by neutrinus). The machine is described in the emulator's documentation
(`docs/clarion/clarion-qy7.md`).

## What you need

- a built `qemu-system-sh4` with the `clarion-qy7` machine,
- **a NOR image of your own head unit**: it is not distributed and must not be published,
- a card image built by the wizard (use a qcow2 overlay in tests so the image itself is not changed).

## Running

```
qemu-img create -f qcow2 -b card.img -F raw card.qcow2
qemu-system-sh4 -M clarion-qy7,wdt=off,paired-card=on,gps=on,gps-lat=50.0617,gps-lon=19.9373 \
  -drive if=pflash,format=qcow2,file=nor.qcow2 \
  -drive if=sd,index=0,format=qcow2,file=card.qcow2 \
  -nographic -icount shift=2,sleep=off -rtc base=2026-12-22T12:00:00,clock=vm \
  -qmp unix:q.sock,server=on,wait=off -serial file:serial.log -monitor none \
  -plugin .../contrib/plugins/libclarion-dbgprint.so,image=nor.bin,image=card.img,out=dbg.log
```

`paired-card=on` emulates a card locked to this unit. The unit reaches the map after about a minute.

QMP (`q.sock`) is used for screenshots (`screendump`), keys (`send-key`) and touch. Host keys: `M` MAP,
`N` MENU, `T` STATUS, `Z` ZERO EMISSION, `O` POWER. Service menu on the map: `M M M O O M`. The emulator
has no steering wheel buttons (TALK, blue); programs meant for them are tested through the autostart:
copy the program to a card with the `auto` patch as `WBA.DLL`, and its parameters as `WBA.TXT`.

## The `OutputDebugString` log

An emulator plugin writes `OutputDebugString` output to a file. **Warning:** the factory SD driver writes
the card password bytes there. Delete the log after a test and never publish it; when searching the log,
filter out the password lines.

## Tested in the emulator (0.6.0)

- normal boot with every button and autostart patch (.181),
- battery screen: event hook, display, CAN logger,
- CARWINGS channel: going to the favourites list and the click,
- alerts: autostart, bar with Polish characters,
- DOOM: start from ZE, menu, game, touch, exit to the map, second start,
- self-lock and unlock from the menu (Polish and English), RESTART clears the update request.

The emulator does not keep SRAM between runs, so `CApi_SetBootMode(0)` alone cannot be tested there;
hence the RESTART button on the self-lock screen.
