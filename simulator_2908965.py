#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run:
    python3 simulator_2908965.py -a "add $s0, $a1, $t7"
      Output: 00af8020

    python3 simulator_2908965.py -m "00af8020"
      Output: add $s0, $a1, $t7

Supported instructions: add, addi, sub, sll, srl, lw, sw.
"""

import argparse
import sys

def get_register_mappings():
    """
    Returns two dictionaries: reg_to_num and num_to_reg.
      reg_to_num: mapping from register name (e.g. "$s0") to register number (16).
      num_to_reg: reverse mapping from register number (16) to register name ("$s0").
    """
    reg_to_num = {
        "$zero": 0, "$at": 1,
        "$v0": 2, "$v1": 3,
        "$a0": 4, "$a1": 5, "$a2": 6, "$a3": 7,
        "$t0": 8, "$t1": 9, "$t2": 10, "$t3": 11,
        "$t4": 12, "$t5": 13, "$t6": 14, "$t7": 15,
        "$s0": 16, "$s1": 17, "$s2": 18, "$s3": 19,
        "$s4": 20, "$s5": 21, "$s6": 22, "$s7": 23,
        "$t8": 24, "$t9": 25,
        "$k0": 26, "$k1": 27,
        "$gp": 28, "$sp": 29, "$fp": 30, "$ra": 31
    }
    num_to_reg = {num: reg for reg, num in reg_to_num.items()}
    return reg_to_num, num_to_reg

def assembly_to_machine(asm_str):
    """
    Converts a single MIPS assembly instruction (supported instructions only)
    into its corresponding machine code in hexadecimal (8 hex digits).
    """
    reg_to_num, _ = get_register_mappings()

    # Replace commas with spaces and split into tokens
    tokens = asm_str.replace(',', ' ').split()
    if len(tokens) == 0:
        sys.exit("Empty assembly instruction.")

    instr = tokens[0].lower()
    
    # Initialize fields
    opcode = 0
    rs = rt = rd = shamt = funct = 0
    immediate = 0

    if instr in ["add", "sub"]:
        # Format: instr $rd, $rs, $rt
        if len(tokens) != 4:
            sys.exit("Invalid format for R-type instruction: expected 3 operands. " +
                     f"Tokens: {tokens}")
        rd = reg_to_num.get(tokens[1])
        rs = reg_to_num.get(tokens[2])
        rt = reg_to_num.get(tokens[3])
        if rd is None or rs is None or rt is None:
            sys.exit(f"Invalid register name(s). Tokens: {tokens}")
        shamt = 0
        opcode = 0
        funct = 0x20 if instr == "add" else 0x22

    elif instr in ["sll", "srl"]:
        # Format: instr $rd, $rt, shamt
        if len(tokens) != 4:
            sys.exit("Invalid format for shift instruction: expected 3 operands. " +
                     f"Tokens: {tokens}")
        rd = reg_to_num.get(tokens[1])
        rt = reg_to_num.get(tokens[2])
        if rd is None or rt is None:
            sys.exit(f"Invalid register name(s). Tokens: {tokens}")
        try:
            shamt = int(tokens[3], 0)
        except ValueError:
            sys.exit("Invalid shift amount.")
        rs = 0  # For shift instructions, rs is always 0.
        opcode = 0
        funct = 0x00 if instr == "sll" else 0x02

    elif instr == "addi":
        # Format: addi $rt, $rs, immediate
        if len(tokens) != 4:
            sys.exit("Invalid format for addi: expected 3 operands. " +
                     f"Tokens: {tokens}")
        rt = reg_to_num.get(tokens[1])
        rs = reg_to_num.get(tokens[2])
        if rt is None or rs is None:
            sys.exit(f"Invalid register name(s). Tokens: {tokens}")
        try:
            immediate = int(tokens[3], 0) & 0xFFFF  # 16-bit truncation
        except ValueError:
            sys.exit("Invalid immediate value.")
        opcode = 0x8

    elif instr in ["lw", "sw"]:
        # Format: lw/sw $rt, offset($rs)
        if len(tokens) != 3:
            sys.exit("Invalid format for lw/sw: expected 2 operands. " +
                     f"Tokens: {tokens}")
        rt = reg_to_num.get(tokens[1])
        if rt is None:
            sys.exit(f"Invalid register name(s). Tokens: {tokens}")
        operand = tokens[2]
        try:
            offset_str, rest = operand.split('(')
            immediate = int(offset_str, 0) & 0xFFFF
            rs_str = rest.rstrip(')')
            rs = reg_to_num.get(rs_str)
        except Exception:
            sys.exit("Invalid memory operand format; expected offset($rs), e.g. lw $t1, 100($s0)")
        if rs is None:
            sys.exit(f"Invalid register name: {rs_str}")
        opcode = 0x23 if instr == "lw" else 0x2B

    else:
        sys.exit("Unsupported instruction: " + instr)

    # Build the 32-bit machine code
    machine_code = 0
    if opcode == 0:  # R-type
        machine_code |= (opcode & 0x3F) << 26
        machine_code |= (rs & 0x1F) << 21
        machine_code |= (rt & 0x1F) << 16
        machine_code |= (rd & 0x1F) << 11
        machine_code |= (shamt & 0x1F) << 6
        machine_code |= (funct & 0x3F)
    else:
        # I-type
        machine_code |= (opcode & 0x3F) << 26
        machine_code |= (rs & 0x1F) << 21
        machine_code |= (rt & 0x1F) << 16
        machine_code |= (immediate & 0xFFFF)

    return f"{machine_code:08x}"

def machine_to_assembly(machine_str):
    """
    Converts an 8-hex-digit machine code string into the corresponding
    MIPS assembly instruction (supported instructions only).
    """
    reg_to_num, num_to_reg = get_register_mappings()
    try:
        code = int(machine_str, 16)
    except ValueError:
        sys.exit("Invalid machine code: must be a hex number.")

    opcode = (code >> 26) & 0x3F

    if opcode == 0:
        # R-type
        rs = (code >> 21) & 0x1F
        rt = (code >> 16) & 0x1F
        rd = (code >> 11) & 0x1F
        shamt = (code >> 6) & 0x1F
        funct = code & 0x3F
        if funct == 0x20:
            return f"add {num_to_reg[rd]}, {num_to_reg[rs]}, {num_to_reg[rt]}"
        elif funct == 0x22:
            return f"sub {num_to_reg[rd]}, {num_to_reg[rs]}, {num_to_reg[rt]}"
        elif funct == 0x00:
            return f"sll {num_to_reg[rd]}, {num_to_reg[rt]}, {shamt}"
        elif funct == 0x02:
            return f"srl {num_to_reg[rd]}, {num_to_reg[rt]}, {shamt}"
        else:
            sys.exit(f"Unsupported R-type funct code: 0x{funct:x}")

    else:
        # I-type
        rs = (code >> 21) & 0x1F
        rt = (code >> 16) & 0x1F
        imm_16 = code & 0xFFFF

        # Sign-extend if negative
        if imm_16 & 0x8000:
            imm_16 -= 0x10000

        if opcode == 0x8:
            return f"addi {num_to_reg[rt]}, {num_to_reg[rs]}, {imm_16}"
        elif opcode == 0x23:
            return f"lw {num_to_reg[rt]}, {imm_16}({num_to_reg[rs]})"
        elif opcode == 0x2B:
            return f"sw {num_to_reg[rt]}, {imm_16}({num_to_reg[rs]})"
        else:
            sys.exit(f"Unsupported I-type opcode: 0x{opcode:x}")

def parse_args():
    """
    Parse command-line arguments for the simulator.
    I strongly recommend enclosing assembly instructions in single quotes
    if they contain $, to avoid shell expansion.
    """
    parser = argparse.ArgumentParser(
        description="Simulator: Transfer between MIPS assembly and machine code"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "-a", "--asm",
        help="Input assembly instruction. Example: -a 'add $s0, $a1, $t7'"
    )
    group.add_argument("-m", "--machine", help="Input machine code (8 hex characters).")
    return parser.parse_args()

def main():
    args = parse_args()
    if args.asm:
        result = assembly_to_machine(args.asm)
        print(result)
    elif args.machine:
        result = machine_to_assembly(args.machine)
        print(result)

if __name__ == '__main__':
    main()
