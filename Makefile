# Canon imagePROGRAF PRO-300 native CUPS driver
# SPDX-License-Identifier: GPL-2.0-or-later

PREFIX     ?= /usr
DESTDIR    ?=
CUPS_SERVERBIN ?= $(shell cups-config --serverbin 2>/dev/null || echo $(PREFIX)/lib/cups)
PPDDIR     ?= $(PREFIX)/share/ppd/canon-pro300
DATADIR    ?= $(PREFIX)/share/canon-pro300
ICCDIR     ?= $(PREFIX)/share/color/icc/canon-pro300
BINDIR     ?= $(PREFIX)/bin

CC      ?= cc
CFLAGS  ?= -O2 -g
CFLAGS  += -Wall -Wno-deprecated-declarations -Wno-format-truncation
CUPS_CFLAGS := $(shell pkg-config --cflags cups 2>/dev/null)
CUPS_LIBS   := $(shell pkg-config --libs cups 2>/dev/null || echo -lcups)

FILTER = src/filter/rastertocanonpro300
PPD    = ppd/canon-pro300.ppd
CAPABILITY ?= research/pro300-capability-print.xml
MEDIA      ?= data/media.json

.PHONY: all filter ppd test install uninstall clean canon-data

all: filter ppd

filter: $(FILTER)

$(FILTER): src/filter/rastertocanonpro300.c
	$(CC) $(CFLAGS) $(CUPS_CFLAGS) -o $@ $< $(CUPS_LIBS) -lm $(LDFLAGS)

ppd: $(PPD)

# The media table is built from Canon's installer by "make canon-data"; it is
# not shipped, because it comes from Canon's files.
$(MEDIA):
	@echo "$(MEDIA) is missing. Download Canon's PRO-300 Windows driver installer" >&2
	@echo "from Canon's support site and run:" >&2
	@echo "  make canon-data CANON_EXE=/path/to/pd__-win-pro_300-1_02-ea34_2.exe" >&2
	@exit 1

$(PPD): ppd/gen_ppd.py $(CAPABILITY) $(MEDIA)
	python3 -I ppd/gen_ppd.py $(CAPABILITY) $(MEDIA) > $@.tmp && mv $@.tmp $@

# Extract Canon's ICC profiles and media database from Canon's own Windows
# installer (download it from Canon; it is not redistributed here):
#   make canon-data CANON_EXE=~/Downloads/pd__-win-pro_300-1_02-ea34_2.exe
canon-data:
	@test -n "$(CANON_EXE)" || { echo "Set CANON_EXE=/path/to/Canon PRO-300 Windows driver .exe"; exit 1; }
	@mkdir -p $(dir $(MEDIA))
	tools/extract_canon.sh "$(CANON_EXE)" build/canon
	python3 -I tools/hmi_table.py build/canon/hmi research/pro300-media-info.xml > $(MEDIA).tmp && mv $(MEDIA).tmp $(MEDIA)

test: all
	tests/run_offline.sh

install: all
	install -Dm755 $(FILTER) $(DESTDIR)$(CUPS_SERVERBIN)/filter/rastertocanonpro300
	install -Dm755 src/filter/commandtocanonpro300 $(DESTDIR)$(CUPS_SERVERBIN)/filter/commandtocanonpro300
	install -Dm755 src/backend/canonpro300 $(DESTDIR)$(CUPS_SERVERBIN)/backend/canonpro300
	install -Dm644 $(PPD) $(DESTDIR)$(PPDDIR)/canon-pro300.ppd
	install -Dm644 src/canonpro300/__init__.py $(DESTDIR)$(DATADIR)/python/canonpro300/__init__.py
	install -Dm644 src/canonpro300/ivec.py $(DESTDIR)$(DATADIR)/python/canonpro300/ivec.py
	install -Dm644 src/canonpro300/status.py $(DESTDIR)$(DATADIR)/python/canonpro300/status.py
	install -Dm644 $(MEDIA) $(DESTDIR)$(DATADIR)/media.json
	install -Dm755 src/pro300-maint $(DESTDIR)$(BINDIR)/pro300-maint
	if [ -d build/canon/icc ]; then \
		install -d $(DESTDIR)$(ICCDIR); \
		install -m644 build/canon/icc/*.icc $(DESTDIR)$(ICCDIR)/; \
	fi

uninstall:
	rm -f $(DESTDIR)$(CUPS_SERVERBIN)/filter/rastertocanonpro300 \
	      $(DESTDIR)$(CUPS_SERVERBIN)/filter/commandtocanonpro300 \
	      $(DESTDIR)$(CUPS_SERVERBIN)/backend/canonpro300 \
	      $(DESTDIR)$(BINDIR)/pro300-maint
	rm -rf $(DESTDIR)$(PPDDIR) $(DESTDIR)$(DATADIR) $(DESTDIR)$(ICCDIR)

clean:
	rm -f $(FILTER) $(PPD) $(PPD).tmp
	rm -rf build tools/__pycache__ src/canonpro300/__pycache__
