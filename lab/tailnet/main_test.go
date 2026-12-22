package main

import (
	"crypto/sha256"
	"fmt"
	"testing"
)

func TestRefuseOutsideGuest(t *testing.T) {
	for _, pair := range [][2]string{
		{"samsung,r8q", "r8q.net_test"},
		{"linux,dummy-virt", "root=/dev/vda"},
		{"linux,dummy-virt", "fake=r8q.net_test"},
		{"x-linux,dummy-virt", "r8q.net_test"},
	} {
		if permitted(pair[0], pair[1]) {
			t.Fatal("unsafe environment")
		}
	}
	if !permitted("linux,dummy-virt\x00", "root=/dev/vda r8q.net_test") {
		t.Fatal("guest not recognized")
	}
}

func TestOnlyPinnedLocalRelay(t *testing.T) {
	cert := []byte("synthetic")
	dm := relayMap(cert)
	if len(dm.Regions) != 1 || len(dm.Regions[1].Nodes) != 1 {
		t.Fatal("unexpected fallback relay")
	}
	node := dm.Regions[1].Nodes[0]
	if node.IPv4 != "192.168.78.2" || node.HostName != node.IPv4 || node.InsecureForTests ||
		node.CertName != fmt.Sprintf("sha256-raw:%x", sha256.Sum256(cert)) {
		t.Fatal("unexpected relay endpoint or missing certificate pin")
	}
}
