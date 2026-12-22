// SPDX-License-Identifier: MIT
// Isolated control and relay for two disposable clients in the QEMU test.
// The control implementation comes from Tailscale's own integration fixtures.
package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"log"
	"math/big"
	"net"
	"net/http"
	"os"
	"slices"
	"strings"
	"time"

	"tailscale.com/derp/derpserver"
	"tailscale.com/net/stun"
	"tailscale.com/tailcfg"
	"tailscale.com/tstest/integration/testcontrol"
	"tailscale.com/types/key"
)

const serverIP = "192.168.78.2"

func permitted(compatible, cmdline string) bool {
	return slices.Contains(strings.Split(compatible, "\x00"), "linux,dummy-virt") &&
		slices.Contains(strings.Fields(cmdline), "r8q.net_test")
}

func relayMap(cert []byte) *tailcfg.DERPMap {
	node := &tailcfg.DERPNode{
		Name: "1a", RegionID: 1, HostName: serverIP, IPv4: serverIP, IPv6: "none",
		DERPPort: 8443, STUNPort: 3478, CertName: fmt.Sprintf("sha256-raw:%x", sha256.Sum256(cert)),
	}
	region := &tailcfg.DERPRegion{RegionID: 1, RegionCode: "lab", Nodes: []*tailcfg.DERPNode{node}}
	return &tailcfg.DERPMap{
		Regions: map[tailcfg.DERPRegionID]*tailcfg.DERPRegion{1: region}, OmitDefaultRegions: true,
	}
}

func certificate() tls.Certificate {
	pub, private, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		log.Fatal(err)
	}
	now := time.Now()
	tmpl := &x509.Certificate{
		SerialNumber: big.NewInt(1), NotBefore: now.Add(-time.Minute), NotAfter: now.Add(time.Hour),
		IPAddresses: []net.IP{net.ParseIP(serverIP)}, KeyUsage: x509.KeyUsageDigitalSignature,
		ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},
	}
	raw, err := x509.CreateCertificate(rand.Reader, tmpl, tmpl, pub, private)
	if err != nil {
		log.Fatal(err)
	}
	return tls.Certificate{Certificate: [][]byte{raw}, PrivateKey: private}
}

func serveSTUN(conn *net.UDPConn) {
	buf := make([]byte, 1500)
	for {
		n, peer, err := conn.ReadFromUDPAddrPort(buf)
		if err != nil {
			return
		}
		if tx, err := stun.ParseBindingRequest(buf[:n]); err == nil {
			conn.WriteToUDPAddrPort(stun.Response(tx, peer), peer)
		}
	}
}

func main() {
	compat, _ := os.ReadFile("/sys/firmware/devicetree/base/compatible")
	args, _ := os.ReadFile("/proc/cmdline")
	if !permitted(string(compat), string(args)) {
		log.Fatal("Only available in the isolated QEMU tailnet test")
	}
	quiet := func(string, ...any) {}
	cert := certificate()
	relay, err := tls.Listen("tcp4", serverIP+":8443", &tls.Config{
		MinVersion: tls.VersionTLS12, Certificates: []tls.Certificate{cert},
		NextProtos: []string{"http/1.1"},
	})
	if err != nil {
		log.Fatal(err)
	}
	derp := derpserver.New(key.NewNode(), quiet)
	go func() { log.Fatal(http.Serve(relay, derpserver.Handler(derp))) }()
	udp, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.ParseIP(serverIP), Port: 3478})
	if err != nil {
		log.Fatal(err)
	}
	go serveSTUN(udp)
	ctl := &testcontrol.Server{
		Logf: quiet, AllNodesSameUser: true, DERPMap: relayMap(cert.Certificate[0]),
	}
	control := &http.Server{Addr: serverIP + ":8080", Handler: ctl, ReadHeaderTimeout: 10 * time.Second}
	log.Fatal(control.ListenAndServe())
}
