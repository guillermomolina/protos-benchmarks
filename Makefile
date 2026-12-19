# THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
# ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina. ANY USE, PUBLIC
# DISPLAY, PUBLIC PERFORMANCE, REPRODUCTION OR DISTRIBUTION OF, OR PREPARATION OF
# DERIVATIVE WORKS BASED ON, THE LICENSED WORK CONSTITUTES RECIPIENT'S ACCEPTANCE
# OF THIS LICENSE AND ITS TERMS, WHETHER OR NOT SUCH RECIPIENT READS THE TERMS OF
# THE LICENSE. "LICENSED WORK" AND "RECIPIENT" ARE DEFINED IN THE LICENSE. A COPY
# OF THE LICENSE IS LOCATED IN THE TEXT FILE ENTITLED "LICENSE.TXT" ACCOMPANYING
# THE CONTENTS OF THIS FILE. IF A COPY OF THE LICENSE DOES NOT ACCOMPANY THIS
# FILE, A COPY OF THE LICENSE MAY ALSO BE OBTAINED AT THE FOLLOWING WEB SITE:
# https://github.com/guillermomolina/protos-benchmarks
#
# Software distributed under the License is distributed on an "AS IS" basis,
# WITHOUT WARRANTY OF ANY KIND, either express or implied. See the License for
# the specific language governing rights and limitations under the License.

PYTHON ?= python3
HARNESS := benchmark.py

CASE ?= primitive-return-literal
# LANGUAGE is also the gettext locale variable; never inherit it from the
# environment. Only a command-line value selects the benchmark language.
ifneq ($(origin LANGUAGE),command line)
LANGUAGE := all
endif
PROTOS_VERSION ?=
GRAALJS_VERSION ?=
GRAALPY_VERSION ?=
TRUFFLERUBY_VERSION ?=
PODMAN_RUBY_IMAGE ?= localhost/protos-bench-runner:ruby-40.1.1-graal25.6.5.1
STAGE ?= reference
PROFILE ?= none
TEMPERATURE ?= hot
TIER ?= 2
COMPILATION_ROOT ?= primary
RETAIN_RECOMPILED_TIERS ?= 0
KEEP_GRAPHS ?= 0
WARMUP_CALLS ?= 0
INVOCATIONS ?= 2000
BYTECODE_CALLS ?= 100
BYTECODE_VERSION ?=
FIRST_THRESHOLD ?= 100
LAST_THRESHOLD ?=
JVM_OPTION ?=
FORKS ?=
SURFACE ?= canonical
CPU ?=
OUTPUT ?=
PROTOS_REPO ?= $(abspath ../protos)
PODMAN_IMAGE ?= localhost/protos-bench-runner:graal25.6.5.1-standalone
PROTOS_IMAGE ?= localhost/protos-bench-runner:protos-graal25.6.5.1-standalone

ARGS = --case "$(CASE)" --language "$(LANGUAGE)" --stage "$(STAGE)" \
       --profile "$(PROFILE)" --surface "$(SURFACE)" \
       --temperature "$(TEMPERATURE)" \
       --product "$(PROTOS_REPO)" --image "$(PODMAN_IMAGE)" \
       --protos-image "$(PROTOS_IMAGE)" \
       --ruby-image "$(PODMAN_RUBY_IMAGE)" \
       $(if $(strip $(PROTOS_VERSION)),--protos-version "$(PROTOS_VERSION)",) \
       $(if $(strip $(GRAALJS_VERSION)),--js-version "$(GRAALJS_VERSION)",) \
       $(if $(strip $(GRAALPY_VERSION)),--python-version "$(GRAALPY_VERSION)",) \
       $(if $(strip $(TRUFFLERUBY_VERSION)),--ruby-version "$(TRUFFLERUBY_VERSION)",) \
       $(if $(strip $(CPU)),--cpu "$(CPU)",) \
       $(if $(strip $(FORKS)),--forks "$(FORKS)",) \
       $(if $(strip $(OUTPUT)),--output "$(OUTPUT)",)

.PHONY: image-build-ruby image-status-ruby case-index case-index-check
.PHONY: help validate correctness measure smoke graphs-capture graphs-analyze graphs-summarize graphs-verify image-status image-build peer-prepare cold-capture cold-analyze cold-summarize bytecode-capture structural-report bytecode-prepare product-prepare runtime-prepare

help:
	@$(PYTHON) $(HARNESS) --help

validate:
	@$(PYTHON) $(HARNESS) validate

case-index:
	@$(PYTHON) harness/case_index.py

case-index-check:
	@$(PYTHON) harness/case_index.py --check

correctness:
	@$(PYTHON) $(HARNESS) correctness $(ARGS)

measure:
	@$(PYTHON) $(HARNESS) measure $(ARGS)

smoke:
	@$(PYTHON) $(HARNESS) smoke $(ARGS)

graphs-capture:
	@$(PYTHON) $(HARNESS) graphs-capture $(ARGS)

graphs-analyze:
	@$(PYTHON) $(HARNESS) graphs-analyze $(ARGS) $(if $(filter 1,$(KEEP_GRAPHS)),--keep-graphs,)

graphs-summarize:
	@$(PYTHON) $(HARNESS) graphs-summarize $(ARGS)

graphs-verify:
	@$(PYTHON) $(HARNESS) graphs-verify $(ARGS)

bytecode-prepare:
	@$(PYTHON) $(HARNESS) bytecode-prepare \
	    --image "$(PODMAN_IMAGE)" --ruby-image "$(PODMAN_RUBY_IMAGE)" \
	    --language "$(LANGUAGE)" \
	    $(if $(strip $(BYTECODE_VERSION)),--bytecode-version "$(BYTECODE_VERSION)",)

peer-prepare:
	@$(PYTHON) $(HARNESS) peer-prepare $(ARGS)

product-prepare:
	@$(PYTHON) $(HARNESS) product-prepare --product "$(PROTOS_REPO)" --image "$(PODMAN_IMAGE)" --protos-image "$(PROTOS_IMAGE)" $(if $(strip $(PROTOS_VERSION)),--protos-version "$(PROTOS_VERSION)",)

runtime-prepare:
	@$(MAKE) --no-print-directory image-status
	@$(MAKE) --no-print-directory product-prepare
	@$(MAKE) --no-print-directory peer-prepare LANGUAGE=all

image-status:
	@$(PYTHON) $(HARNESS) image-status --language "$(LANGUAGE)" \
	    --image "$(PODMAN_IMAGE)" --protos-image "$(PROTOS_IMAGE)" --ruby-image "$(PODMAN_RUBY_IMAGE)"

image-build:
	@$(PYTHON) $(HARNESS) image-build --language "$(LANGUAGE)" \
	    --image "$(PODMAN_IMAGE)" --protos-image "$(PROTOS_IMAGE)" --ruby-image "$(PODMAN_RUBY_IMAGE)"

image-build-ruby:
	@$(MAKE) --no-print-directory image-build LANGUAGE=ruby

image-status-ruby:
	@$(MAKE) --no-print-directory image-status LANGUAGE=ruby

COLD_ARGS = --tier "$(TIER)" --root "$(COMPILATION_ROOT)" \
            --warmup-calls "$(WARMUP_CALLS)" \
            --invocations "$(INVOCATIONS)" \
            --first-threshold "$(FIRST_THRESHOLD)" \
            $(if $(strip $(LAST_THRESHOLD)),--last-threshold "$(LAST_THRESHOLD)",) \
            $(if $(strip $(JVM_OPTION)),--jvm-option="$(JVM_OPTION)",) \
            $(if $(filter 1,$(RETAIN_RECOMPILED_TIERS)),--retain-recompiled-tiers,)

bytecode-capture:
	@$(PYTHON) $(HARNESS) bytecode-capture $(ARGS) --bytecode-calls "$(BYTECODE_CALLS)"

cold-capture:
	@$(PYTHON) $(HARNESS) cold-capture $(ARGS) $(COLD_ARGS)

cold-analyze:
	@$(PYTHON) $(HARNESS) cold-analyze $(ARGS) $(COLD_ARGS) $(if $(filter 1,$(KEEP_GRAPHS)),--keep-graphs,)

cold-summarize:
	@$(PYTHON) $(HARNESS) cold-summarize $(ARGS) $(COLD_ARGS)

STRUCTURAL_TIER1_DIR ?=
STRUCTURAL_TIER2_DIR ?=

structural-report:
	@$(PYTHON) $(HARNESS) structural-report $(ARGS) \
	    $(if $(strip $(STRUCTURAL_TIER1_DIR)),--tier1-dir "$(STRUCTURAL_TIER1_DIR)",) \
	    $(if $(strip $(STRUCTURAL_TIER2_DIR)),--tier2-dir "$(STRUCTURAL_TIER2_DIR)",)
