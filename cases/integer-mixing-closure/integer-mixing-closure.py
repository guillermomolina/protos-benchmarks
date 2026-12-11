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

def run():
    mask = 4294967295
    words = [1779033703, 3144134277, 1013904242, 2773480762]
    checksum = 0
    block = 0

    while block < 256:
        a = words[0]
        def rounds():
            nonlocal a
            round = 0

            while round < 64:
                slot = round & 3
                if (round & 1) == 0:
                    word = (words[slot] + a) & mask
                else:
                    word = (words[(slot + 1) & 3] ^ a) & mask

                mixed = ((word >> 2) | (word << 30)) ^ a
                a = (mixed + word + block + round) & mask
                words[slot] = a
                round = round + 1

        rounds()

        checksum = (checksum + a) & mask
        block = block + 1

    return checksum


truffleRun = run
