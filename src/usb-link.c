// SPDX-License-Identifier: MIT
// One bounded serial handshake, then a byte stream to the local SSH daemon.
// No user data selects a host, port, path or command.
#define _DEFAULT_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <termios.h>
#include <unistd.h>

#define REQUEST "R8Q/1 CONNECT\n"
#define ACCEPT "R8Q/1 OK\n"

struct channel {
    unsigned char data[32768 + 2];
    size_t head, tail;
    int eof;
};

static int transient(void)
{
    return errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK;
}

static int pump(int serial, int ssh)
{
    struct pollfd fd[2] = {{serial, 0, 0}, {ssh, 0, 0}};
    struct channel q[2] = {0};
    for (int i = 0; i < 2; ++i) {
        int flags = fcntl(fd[i].fd, F_GETFL);
        if (flags < 0 || fcntl(fd[i].fd, F_SETFL, flags | O_NONBLOCK) < 0)
            return 1;
    }
    for (;;) {
        for (int i = 0; i < 2; ++i) {
            if (q[i].eof && q[i].head == q[i].tail)
                return 0;
            fd[i].events = q[i].tail == 0 ? POLLIN : 0;
            if (q[1-i].head < q[1-i].tail)
                fd[i].events |= POLLOUT;
        }
        int ready = poll(fd, 2, 180000);
        if (ready < 0 && errno == EINTR)
            continue;
        if (ready <= 0)
            return 1;
        for (int i = 0; i < 2; ++i) {
            short flags = fd[i].revents;
            struct channel *in = &q[i], *out = &q[1-i];
            if (flags & (POLLERR | POLLNVAL))
                return 1;
            if (flags & POLLOUT) {
                ssize_t n = write(fd[i].fd, out->data + out->head, out->tail - out->head);
                if (n == 0 || (n < 0 && !transient()))
                    return 1;
                if (n > 0) {
                    out->head += (size_t)n;
                    if (out->head == out->tail)
                        out->head = out->tail = 0;
                }
            }
            if ((flags & (POLLIN | POLLHUP)) && in->tail == 0 && !in->eof) {
                // CDC ACM has no reliable peer EOF. Prefix each SSH-to-host
                // chunk with a network-order length, including the final zero.
                ssize_t n = read(fd[i].fd, in->data + (i ? 2 : 0), 32768);
                if (n < 0 && !transient())
                    return 1;
                if (n >= 0) {
                    if (i) {
                        uint16_t len = htons((uint16_t)n);
                        memcpy(in->data, &len, 2);
                    }
                    in->tail = (size_t)n + (i ? 2 : 0);
                }
                if (n == 0)
                    in->eof = 1;
            }
        }
    }
}

static int line(int fd, const char *reply)
{
    size_t left = strlen(reply);
    while (left) {
        ssize_t n = write(fd, reply, left);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return 1;
        left -= (size_t)n;
        reply += n;
    }
    return tcdrain(fd) < 0;
}

int main(int argc, char **argv)
{
    struct sockaddr_in addr = {.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    struct termios t;
    char *end;
    if (argc != 3)
        return 2;
    long port = strtol(argv[2], &end, 10);
    if (*end || port < 1 || port > 65535)
        return 2;
    addr.sin_port = htons((unsigned short)port);
    int fd = open(argv[1], O_RDWR | O_NOCTTY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0 || tcgetattr(fd, &t) < 0)
        return 1;
    cfmakeraw(&t);
    t.c_cflag |= CLOCAL | CREAD;
    t.c_cc[VMIN] = 1;
    t.c_cc[VTIME] = 0;
    if (tcsetattr(fd, TCSANOW, &t) < 0)
        return 1;

    // Ignore modem probes and stale bytes left by a disconnected peer.
    char buf[32];
    size_t used = 0;
    for (;;) {
        char c;
        ssize_t n = read(fd, &c, 1);
        if (n < 0 && errno == EINTR)
            continue;
        if (n != 1)
            return 1;
        if (used < sizeof(buf) - 1)
            buf[used++] = c;
        if (c != '\n')
            continue;
        buf[used] = 0;
        if (used == sizeof(REQUEST) - 1 && !memcmp(buf, REQUEST, used))
            break;
        if (used == strlen("R8Q/1 STATUS\n") && !memcmp(buf, "R8Q/1 STATUS\n", used)) {
            // An unauthenticated probe can only see these three availability bits.
            snprintf(buf, sizeof(buf), "R8Q/1 UP %d %d %d\n",
                     !access("/sys/class/block/sda36", F_OK),
                     !access("/sys/class/net/wlan0", F_OK),
                     !access("/sys/class/power_supply/battery/temp", R_OK));
            if (line(fd, buf))
                return 1;
        }
        used = 0;
    }
    signal(SIGPIPE, SIG_IGN);
    int ssh = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, IPPROTO_TCP);
    if (ssh < 0 || connect(ssh, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        line(fd, "R8Q/1 WAIT\n");
        return 1;
    }
    if (line(fd, ACCEPT))
        return 1;
    int status = pump(fd, ssh);
    tcdrain(fd);
    return status;
}
