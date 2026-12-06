/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef EL_BRIDGE_H
#define EL_BRIDGE_H
qbool EL_BridgeActive(void);
void EL_BridgeFrame(void);
void EL_BridgePacket(const byte *data, int length);
void EL_BridgePrint(int level, const char *line, int end);
void EL_BridgePacketEnd(void);
qbool EL_BridgeServerText(const char *text);
void EL_BridgeMove(usercmd_t *command);
void EL_BridgeHeader(sizebuf_t *message);
#endif
