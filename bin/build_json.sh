#!/usr/bin/env bash
# 合并某个数据集的分页 JSONL，按 id 去重并排序，生成该数据集自己的全量 JSON。
# 各数据集完全独立，不做跨数据集合并。
#
# 用法:
#   bin/build_json.sh                       # 默认 compulsory
#   bin/build_json.sh --dataset recommended
#   bin/build_json.sh --dataset guidance
#   bin/build_json.sh [--dataset X] [输出文件]
#   数据集可选: compulsory / recommended / guidance / plan
set -euo pipefail

cd "$(dirname "$0")/.."

dataset="compulsory"
out=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dataset)
      dataset="${2:?--dataset 需要参数}"
      shift 2
      ;;
    -h|--help)
      sed -n '2,12p' "$0"
      exit 0
      ;;
    *)
      out="$1"
      shift
      ;;
  esac
done

case "$dataset" in
  compulsory)
    pages_dir="data/compulsory/pages"
    default_out="data/compulsory/gb_compulsory_current_all.json"
    ;;
  recommended)
    pages_dir="data/recommended/pages"
    default_out="data/recommended/gb_recommended_current_all.json"
    ;;
  guidance)
    pages_dir="data/guidance/pages"
    default_out="data/guidance/gb_guidance_current_all.json"
    ;;
  plan)
    pages_dir="data/plan/pages"
    default_out="data/plan/gb_plan_all.json"
    ;;
  *)
    echo "错误：未知数据集 '$dataset'（可选：compulsory / recommended / guidance / plan）" >&2
    exit 1
    ;;
esac

out="${out:-$default_out}"

shopt -s nullglob
files=("$pages_dir"/page_*.jsonl)
if [ "${#files[@]}" -eq 0 ]; then
  echo "错误：$pages_dir/ 下没有 page_*.jsonl，请先运行 fetch_gb.py --dataset $dataset" >&2
  exit 1
fi

mkdir -p "$(dirname "$out")"
tmp="${out}.tmp"

# -s 把所有 JSONL 流合并成一个数组；unique_by(.id) 去重；再按标准号和 id 排序
jq -s '
  map(select(type == "object"))
  | unique_by(.id // .STD_CODE3)
  | sort_by(.STD_CODE3 // "", .id // "")
' "${files[@]}" > "$tmp"

mv "$tmp" "$out"

total=$(jq 'length' "$out")
echo "数据集: $dataset"
echo "已生成: $out"
echo "唯一记录数: $total"
