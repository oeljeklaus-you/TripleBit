# Uniform volatile feature availability. AUTO is intentionally OFF today.
# The existing private stage eligibility and runtime fallback are unchanged.
TRIPLEBIT_VOLATILE_S2 ?= AUTO
override _tb_vf_default_S2 := OFF
override _tb_vf_macro_S2 := TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
TRIPLEBIT_VOLATILE_P1 ?= AUTO
override _tb_vf_default_P1 := OFF
override _tb_vf_macro_P1 := TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
TRIPLEBIT_VOLATILE_B1 ?= AUTO
override _tb_vf_default_B1 := OFF
override _tb_vf_macro_B1 := TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION

override _tb_vf_raw_flags := $(strip $(CPPFLAGS) $(CXXFLAGS))

ifneq ($(words $(TRIPLEBIT_VOLATILE_S2)),1)
$(error TRIPLEBIT_VOLATILE_S2 must be AUTO, ON or OFF)
endif
ifneq ($(filter AUTO ON OFF,$(TRIPLEBIT_VOLATILE_S2)),$(TRIPLEBIT_VOLATILE_S2))
$(error TRIPLEBIT_VOLATILE_S2 must be AUTO, ON or OFF)
endif
override _tb_vf_raw_S2 := $(strip $(foreach _token,$(_tb_vf_raw_flags),$(if $(findstring $(_tb_vf_macro_S2),$(_token)),$(_token))))
ifneq ($(_tb_vf_raw_S2),)
ifneq ($(words $(_tb_vf_raw_S2)),1)
$(error Duplicate or ambiguous legacy volatile definition: $(_tb_vf_macro_S2))
endif
ifeq ($(filter -D$(_tb_vf_macro_S2) -D$(_tb_vf_macro_S2)=1,$(_tb_vf_raw_S2)),)
$(error Ambiguous legacy volatile definition: $(_tb_vf_macro_S2); use AUTO/ON/OFF or -D$(_tb_vf_macro_S2)[=1])
endif
endif

ifneq ($(words $(TRIPLEBIT_VOLATILE_P1)),1)
$(error TRIPLEBIT_VOLATILE_P1 must be AUTO, ON or OFF)
endif
ifneq ($(filter AUTO ON OFF,$(TRIPLEBIT_VOLATILE_P1)),$(TRIPLEBIT_VOLATILE_P1))
$(error TRIPLEBIT_VOLATILE_P1 must be AUTO, ON or OFF)
endif
override _tb_vf_raw_P1 := $(strip $(foreach _token,$(_tb_vf_raw_flags),$(if $(findstring $(_tb_vf_macro_P1),$(_token)),$(_token))))
ifneq ($(_tb_vf_raw_P1),)
ifneq ($(words $(_tb_vf_raw_P1)),1)
$(error Duplicate or ambiguous legacy volatile definition: $(_tb_vf_macro_P1))
endif
ifeq ($(filter -D$(_tb_vf_macro_P1) -D$(_tb_vf_macro_P1)=1,$(_tb_vf_raw_P1)),)
$(error Ambiguous legacy volatile definition: $(_tb_vf_macro_P1); use AUTO/ON/OFF or -D$(_tb_vf_macro_P1)[=1])
endif
endif

ifneq ($(words $(TRIPLEBIT_VOLATILE_B1)),1)
$(error TRIPLEBIT_VOLATILE_B1 must be AUTO, ON or OFF)
endif
ifneq ($(filter AUTO ON OFF,$(TRIPLEBIT_VOLATILE_B1)),$(TRIPLEBIT_VOLATILE_B1))
$(error TRIPLEBIT_VOLATILE_B1 must be AUTO, ON or OFF)
endif
override _tb_vf_raw_B1 := $(strip $(foreach _token,$(_tb_vf_raw_flags),$(if $(findstring $(_tb_vf_macro_B1),$(_token)),$(_token))))
ifneq ($(_tb_vf_raw_B1),)
ifneq ($(words $(_tb_vf_raw_B1)),1)
$(error Duplicate or ambiguous legacy volatile definition: $(_tb_vf_macro_B1))
endif
ifeq ($(filter -D$(_tb_vf_macro_B1) -D$(_tb_vf_macro_B1)=1,$(_tb_vf_raw_B1)),)
$(error Ambiguous legacy volatile definition: $(_tb_vf_macro_B1); use AUTO/ON/OFF or -D$(_tb_vf_macro_B1)[=1])
endif
endif

ifneq ($(strip $(_tb_vf_raw_S2) $(_tb_vf_raw_P1) $(_tb_vf_raw_B1)),)
override _tb_vf_mode := legacy
ifneq ($(TRIPLEBIT_VOLATILE_S2) $(TRIPLEBIT_VOLATILE_P1) $(TRIPLEBIT_VOLATILE_B1),AUTO AUTO AUTO)
$(error Do not mix legacy volatile compiler definitions with explicit TRIPLEBIT_VOLATILE_* options)
endif
override _tb_vf_effective_S2 := $(if $(_tb_vf_raw_S2),ON,OFF)
override _tb_vf_effective_P1 := $(if $(_tb_vf_raw_P1),ON,OFF)
override _tb_vf_effective_B1 := $(if $(_tb_vf_raw_B1),ON,OFF)
else
override _tb_vf_mode := options
override _tb_vf_effective_S2 := $(if $(filter AUTO,$(TRIPLEBIT_VOLATILE_S2)),$(_tb_vf_default_S2),$(TRIPLEBIT_VOLATILE_S2))
override _tb_vf_effective_P1 := $(if $(filter AUTO,$(TRIPLEBIT_VOLATILE_P1)),$(_tb_vf_default_P1),$(TRIPLEBIT_VOLATILE_P1))
override _tb_vf_effective_B1 := $(if $(filter AUTO,$(TRIPLEBIT_VOLATILE_B1)),$(_tb_vf_default_B1),$(TRIPLEBIT_VOLATILE_B1))
endif
ifeq ($(_tb_vf_effective_B1),ON)
ifneq ($(_tb_vf_effective_S2),ON)
$(error Volatile B1 requires volatile S2)
endif
endif

override _tb_vf_definitions :=
ifeq ($(_tb_vf_mode),options)
override _tb_vf_definitions := $(strip $(foreach _feature,S2 P1 B1,$(if $(filter ON,$(_tb_vf_effective_$(_feature))),-D$(_tb_vf_macro_$(_feature))=1)))
endif
override _tb_vf_report := mode=$(_tb_vf_mode) S2=$(_tb_vf_effective_S2) P1=$(_tb_vf_effective_P1) B1=$(_tb_vf_effective_B1)
override _tb_vf_stamp := $(BUILD)/.triplebit-volatile-policy

# Validate on every object traversal, even when an object is up to date.
# A different feature layout must use a fresh BUILD directory or an explicit
# clean; never auto-delete or silently reuse an older unmarked object tree.
.PHONY: _triplebit_volatile_policy_force
_triplebit_volatile_policy_force:
$(_tb_vf_stamp): _triplebit_volatile_policy_force
	@set -eu; report='$(_tb_vf_report)'; stamp='$@'; \
	if [ -L "$$stamp" ]; then echo "Refusing symlink policy stamp: $$stamp" >&2; exit 2; fi; \
	if [ -f "$$stamp" ]; then \
	  actual=$$(cat "$$stamp"); if [ "$$actual" != "$$report" ]; then \
	    echo "Volatile feature policy changed; use a fresh BUILD directory or make clean" >&2; exit 2; fi; \
	  exit 0; \
	fi; \
	if [ -e "$$stamp" ]; then echo "Invalid volatile policy stamp: $$stamp" >&2; exit 2; fi; \
	mkdir -p "$(@D)"; \
	existing=$$(find "$(@D)" -type f -name '*.o' -print) || { echo "Unable to inspect existing build objects" >&2; exit 2; }; \
	if [ -n "$$existing" ]; then \
	  echo "Unmarked build objects; use a fresh BUILD directory or make clean" >&2; exit 2; fi; \
	tmp=$$(mktemp "$(@D)/.triplebit-volatile-policy.XXXXXX"); \
	trap 'rm -f "$$tmp"' EXIT HUP INT TERM; \
	printf '%s\n' "$$report" > "$$tmp"; \
	ln "$$tmp" "$$stamp" 2>/dev/null || :; \
	if [ -L "$$stamp" ] || [ ! -f "$$stamp" ] || [ "$$(cat "$$stamp")" != "$$report" ]; then \
	  echo "Concurrent incompatible volatile feature policy; use separate BUILD directories" >&2; exit 2; fi; \
	printf 'TripleBit volatile feature policy: %s\n' "$$report"
