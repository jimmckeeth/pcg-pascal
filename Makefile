#
# PCG Random Number Generation, Object Pascal Edition.
#
# SPDX-License-Identifier: (Apache-2.0 OR MIT)
#
# Free Pascal build.  Delphi builds from its own .dproj files; this Makefile is
# the FPC/CI path.  Keep the two in sync -- anything load-bearing for
# correctness belongs in a source directive, not in these flags, so that a
# Delphi project with different settings still produces correct code.
#

FPC      ?= fpc
SRCDIR   := src
UNITDIR  := out/units

# -Co- / -Cr- : overflow and range checks OFF.  The LCG step relies on modular
#               wraparound; with checks on it raises at runtime (RTE 215).
#               The sources also carry {$Q-}{$R-}, which overrides these.
# -Mdelphi    : Delphi-compatible dialect, matching the {$MODE DELPHI} sources.
# -vew        : report errors and warnings, suppress notes/hints.
FPCFLAGS ?= -Mdelphi -O2 -Co- -Cr- -Fu$(SRCDIR) -FU$(UNITDIR) -vew

LIBUNITS  := $(wildcard $(SRCDIR)/*.pas)
LOWSRC    := $(wildcard tests/low/*.dpr)
HIGHSRC   := $(wildcard tests/high/*.dpr)
SAMPLESRC := $(wildcard samples/*.dpr)

LOWBIN    := $(LOWSRC:.dpr=)
HIGHBIN   := $(HIGHSRC:.dpr=)
SAMPLEBIN := $(SAMPLESRC:.dpr=)

.PHONY: all lib tests samples test check verify strict clean distclean help
.SUFFIXES:

all: lib tests samples

$(UNITDIR):
	@mkdir -p $(UNITDIR)

# Compile every library unit on its own.  This is a syntax/type check: the
# check programs below pull the units in again via -Fu and FPC resolves the
# dependency order itself.
lib: | $(UNITDIR)
ifeq ($(strip $(LIBUNITS)),)
	@echo 'lib: no units in $(SRCDIR)/ yet -- nothing to build.'
else
	@for u in $(LIBUNITS); do \
	    echo "  FPC  $$u"; \
	    $(FPC) $(FPCFLAGS) "$$u" > /dev/null || exit 1; \
	done
endif

# Executables land beside their sources so tests/run-tests.sh finds them at
# tests/<group>/<name>, matching tests/expected/<group>/<name>.out.
%: %.dpr | $(UNITDIR)
	@echo "  FPC  $<"
	@$(FPC) $(FPCFLAGS) -FE$(@D) $< > /dev/null

tests: lib $(LOWBIN) $(HIGHBIN)
samples: lib $(SAMPLEBIN)

test check: all
	@sh tests/run-tests.sh

# Interim check for the period before the check programs exist: verifies
# PCG.Variants directly against the golden data.  See tools/verify-variants.py.
verify: lib
	@python3 tools/verify-variants.py

# Warnings become errors.  Use before committing; not the default, because a
# port in progress legitimately has unused-parameter warnings.
strict: FPCFLAGS += -Sew
strict: clean all

clean:
	@rm -rf $(UNITDIR) tests/actual
	@rm -f $(LOWBIN) $(HIGHBIN) $(SAMPLEBIN)
	@find . -name '*.o' -o -name '*.ppu' -o -name '*.compiled' \
	    | grep -v -e '^./pcg-c' -e '^./pcg-cpp' -e '^./NIST' | xargs -r rm -f
	@echo 'Cleaned.'

distclean: clean
	@rm -rf out

help:
	@echo 'Targets:'
	@echo '  all       build library units, check programs, and samples (default)'
	@echo '  lib       compile the library units in $(SRCDIR)/ only'
	@echo '  tests     build the check programs'
	@echo '  test      build everything, then diff against tests/expected/'
	@echo '  verify    check PCG.Variants against the golden data (interim)'
	@echo '  strict    rebuild with warnings treated as errors'
	@echo '  clean     remove build output'
	@echo ''
	@echo 'Reference implementations (submodules):'
	@echo '  cd pcg-c   && make test     regenerate/verify the C golden output'
	@echo '  cd pcg-cpp && make test     C++ suite'
