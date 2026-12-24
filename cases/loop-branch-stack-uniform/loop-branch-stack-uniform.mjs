/*
 * THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
 * ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina. ANY USE, PUBLIC
 * DISPLAY, PUBLIC PERFORMANCE, REPRODUCTION OR DISTRIBUTION OF, OR PREPARATION OF
 * DERIVATIVE WORKS BASED ON, THE LICENSED WORK CONSTITUTES RECIPIENT'S ACCEPTANCE
 * OF THIS LICENSE AND ITS TERMS, WHETHER OR NOT SUCH RECIPIENT READS THE TERMS OF
 * THE LICENSE. "LICENSED WORK" AND "RECIPIENT" ARE DEFINED IN THE LICENSE. A COPY
 * OF THE LICENSE IS LOCATED IN THE TEXT FILE ENTITLED "LICENSE.TXT" ACCOMPANYING
 * THE CONTENTS OF THIS FILE. IF A COPY OF THE LICENSE DOES NOT ACCOMPANY THIS
 * FILE, A COPY OF THE LICENSE MAY ALSO BE OBTAINED AT THE FOLLOWING WEB SITE:
 * https://github.com/protoslang/protos-benchmarks
 *
 * Software distributed under the License is distributed on an "AS IS" basis,
 * WITHOUT WARRANTY OF ANY KIND, either express or implied. See the License for
 * the specific language governing rights and limitations under the License.
 */

function pick(a, b, c, d, e, f, g) {
    return g;
}

function run() {
    const marker = "marker";
    let last = marker;
    let index = 0;
    let total = 0;

    while (index < 40000000) {
        last = pick(marker, marker, marker, marker, marker, marker, marker);
        const phase = index % 6144;

        if (phase < 1024) {
            total = (index + (index + (index + (index + (index + (index + 1)))))) % 1000;
        } else if (phase < 2048) {
            total = (index + (index + (index + (index + (index + (index + 1)))))) % 1000;
        } else if (phase < 3072) {
            total = (index + (index + (index + (index + (index + (index + 1)))))) % 1000;
        } else if (phase < 4096) {
            total = (index + (index + (index + (index + (index + (index + 1)))))) % 1000;
        } else if (phase < 5120) {
            total = (index + (index + (index + (index + (index + (index + 1)))))) % 1000;
        } else {
            total = (index + (index + (index + (index + (index + (index + 1)))))) % 1000;
        }

        index = index + 1;
    }

    return total;
}

globalThis.truffleRun = run;
