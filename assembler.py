#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
A simplified MIPS assembler supporting:
 - .data / .text
 - .word / .space
 - add, sub, sll, srl, slt
 - addi, lui, ori, lw, sw, beq, bne, j
 - Pseudo-instruction: la (expanded during Pass 1)

Features and checks:
1) Expands "la $r,label" into two instructions in Pass 1:
      lui $r, upper16(label)
      ori $r, $r, lower16(label)
2) Error checks:
   - Duplicate labels
   - Undefined labels
   - Data/Text boundary checks (>512 bytes)
   - 16-bit offset range warnings
   - Strict register and instruction format checks

Usage:
  python assembler.py file1.asm file2.asm ...

This will produce file1.out, file2.out, etc.
"""

import sys
import os

DATA_BASE_ADDR = 0x00000000
TEXT_BASE_ADDR = 0x00000200
DATA_SIZE = 512    # bytes in data segment
TEXT_SIZE = 512    # bytes in text segment
MEM_SIZE = DATA_SIZE + TEXT_SIZE  # total 1KB

# R-Format opcode (always 0)
R_FORMAT_OPCODE = 0

# R-type function codes
FUNCT_CODES = {
    'add':  0b100000,
    'sub':  0b100010,
    'sll':  0b000000,
    'srl':  0b000010,
    'slt':  0b101010
}

# I-type / J-type opcodes
OPCODES = {
    'addi': 0b001000,
    'lui':  0b001111,
    'ori':  0b001101,
    'lw':   0b100011,
    'sw':   0b101011,
    'beq':  0b000100,
    'bne':  0b000101,
    'j':    0b000010
}

def parse_register(reg_str):
    """
    Parses a string like '$0' into an integer register number [0..31].
    """
    if not reg_str.startswith('$'):
        raise ValueError("Invalid register name: " + str(reg_str))
    try:
        rnum = int(reg_str[1:])
    except:
        raise ValueError("Invalid register name: " + str(reg_str))
    if rnum < 0 or rnum > 31:
        raise ValueError("Register out of range [0..31]: " + str(reg_str))
    return rnum

def to_big_endian_bytes(value):
    """
    Convert a 32-bit integer to 4 bytes in big-endian order.
    """
    return bytes([
        (value >> 24) & 0xFF,
        (value >> 16) & 0xFF,
        (value >> 8) & 0xFF,
        value & 0xFF
    ])

def assemble_r_type(funct, rs, rt, rd, shamt=0):
    """
    R-type format: opcode(6=0) + rs(5) + rt(5) + rd(5) + shamt(5) + funct(6)
    """
    opcode = 0
    val = ((opcode << 26) |
           (rs << 21) |
           (rt << 16) |
           (rd << 11) |
           (shamt << 6) |
           funct)
    return val

def assemble_i_type(opcode, rs, rt, imm16):
    """
    I-type format: opcode(6) + rs(5) + rt(5) + imm(16).
    imm16 is truncated to 16 bits.
    """
    imm16 = imm16 & 0xFFFF
    val = ((opcode << 26) |
           (rs << 21) |
           (rt << 16) |
           imm16)
    return val

def assemble_j_type(opcode, target26):
    """
    J-type format: opcode(6) + target(26).
    target26 = (address >> 2) & 0x3FFFFFF
    """
    target26 = target26 & 0x03FFFFFF
    val = (opcode << 26) | target26
    return val

def parse_line(line):
    """
    Parse a single line.
    Returns (key, operand).
    If empty, returns (None, None).
    If a label (ends with ':'), returns ('label', label_name).
    If it starts with '.', returns (directive, operand).
    Otherwise returns (instruction, operand).
    """
    line = line.strip()
    if not line:
        return None, None

    if line.endswith(':'):
        label_name = line[:-1].strip()
        return 'label', label_name

    if line.startswith('.'):
        parts = line.split(None, 1)
        directive = parts[0]
        operand = ""
        if len(parts) > 1:
            operand = parts[1].strip()
        return directive, operand

    parts = line.split(None, 1)
    inst = parts[0]
    operand = ""
    if len(parts) > 1:
        operand = parts[1].strip()
    return inst, operand

def assemble_file(in_filename, out_filename):
    """
    Assemble a single .asm file into out_filename (1KB MIPS binary).
    """
    memory = bytearray(MEM_SIZE)  # 1KB buffer
    symbol_table = {}    # label -> address
    data_offset = 0
    text_offset = 0
    current_segment = None  # 'data' or 'text'

    instructions = []    # (inst_name, op_str, addr, original_line)
    data_word_list = []  # (addr, value)

    line_num = 0

    try:
        f = open(in_filename, 'r')
    except IOError:
        print("Could not open file: " + str(in_filename))
        return

    with f:
        for raw_line in f:
            line_num += 1
            raw_line = raw_line.rstrip('\n')
            key, operand = parse_line(raw_line)
            if key is None:
                continue  # skip empty

            if key == 'label':
                lbl = operand
                if lbl in symbol_table:
                    print("[Error] Line " + str(line_num) + ": Label '" + lbl + "' is redefined!")
                    return
                if current_segment is None:
                    current_segment = 'data'
                if current_segment == 'data':
                    addr = DATA_BASE_ADDR + data_offset
                else:
                    addr = TEXT_BASE_ADDR + text_offset
                symbol_table[lbl] = addr

            elif key == '.data':
                current_segment = 'data'

            elif key == '.text':
                current_segment = 'text'

            elif key == '.word':
                if current_segment != 'data':
                    print("[Error] Line " + str(line_num) + ": .word outside .data segment!")
                    return
                val_str = operand.strip()
                try:
                    val = int(val_str)
                except:
                    print("[Error] Line " + str(line_num) + ": invalid .word value: " + val_str)
                    return
                if data_offset + 4 > DATA_SIZE:
                    print("[Error] Line " + str(line_num) + ": data segment exceeded 512 bytes!")
                    return
                addr = DATA_BASE_ADDR + data_offset
                data_word_list.append((addr, val))
                data_offset += 4

            elif key == '.space':
                if current_segment != 'data':
                    print("[Error] Line " + str(line_num) + ": .space outside .data segment!")
                    return
                try:
                    n = int(operand.strip())
                except:
                    print("[Error] Line " + str(line_num) + ": invalid .space value: " + operand)
                    return
                need_bytes = 4 * n
                if data_offset + need_bytes > DATA_SIZE:
                    print("[Error] Line " + str(line_num) + ": data segment exceeded 512 bytes!")
                    return
                data_offset += need_bytes

            else:
                if current_segment != 'text':
                    current_segment = 'text'
                if text_offset + 4 > TEXT_SIZE:
                    print("[Error] Line " + str(line_num) + ": text segment exceeded 512 bytes!")
                    return
                inst_addr = TEXT_BASE_ADDR + text_offset

                if key.lower() == 'la':
                    parts = operand.split(',')
                    if len(parts) != 2:
                        print("[Error] Line " + str(line_num) + ": invalid format for la.")
                        return
                    reg_str = parts[0].strip()
                    label_str = parts[1].strip()

                    inst_addr_1 = inst_addr
                    text_offset += 4
                    if text_offset > TEXT_SIZE:
                        print("[Error] Line " + str(line_num) + ": text segment exceeded 512 bytes!")
                        return

                    inst_addr_2 = TEXT_BASE_ADDR + text_offset
                    text_offset += 4
                    if text_offset > TEXT_SIZE:
                        print("[Error] Line " + str(line_num) + ": text segment exceeded 512 bytes!")
                        return

                    instructions.append((
                        'lui',
                        reg_str + ",__upper16__(" + label_str + ")",
                        inst_addr_1,
                        "[la expansion-lui] line " + str(line_num)
                    ))
                    instructions.append((
                        'ori',
                        reg_str + "," + reg_str + ",__lower16__(" + label_str + ")",
                        inst_addr_2,
                        "[la expansion-ori] line " + str(line_num)
                    ))
                else:
                    instructions.append((key, operand, inst_addr, raw_line))
                    text_offset += 4

    for (addr, val) in data_word_list:
        offset_in_mem = addr - DATA_BASE_ADDR
        b = to_big_endian_bytes(val)
        memory[offset_in_mem:offset_in_mem+4] = b

    for (inst_name, op_str, inst_addr, orig_line) in instructions:
        offset_in_mem = (inst_addr - TEXT_BASE_ADDR) + DATA_SIZE
        inst_lower = inst_name.lower()

        if inst_lower in FUNCT_CODES:
            funct = FUNCT_CODES[inst_lower]
            parts = op_str.split(',')
            if inst_lower in ['sll', 'srl']:
                if len(parts) != 3:
                    print("[Error] invalid format for " + inst_lower + ": " + orig_line)
                    return
                rd_str = parts[0].strip()
                rt_str = parts[1].strip()
                shamt_str = parts[2].strip()
                try:
                    shamt_val = int(shamt_str)
                except:
                    print("[Error] invalid shamt: " + shamt_str)
                    return
                try:
                    rd = parse_register(rd_str)
                    rt = parse_register(rt_str)
                except ValueError as e:
                    print("[Error] " + str(e))
                    return
                rs = 0
                if shamt_val < 0 or shamt_val > 31:
                    print("[Warning] shift amount out of range: " + str(shamt_val))
                code_val = assemble_r_type(funct, rs, rt, rd, shamt_val)
                memory[offset_in_mem:offset_in_mem+4] = to_big_endian_bytes(code_val)
            else:
                if len(parts) != 3:
                    print("[Error] invalid format for " + inst_lower + ": " + orig_line)
                    return
                rd_str = parts[0].strip()
                rs_str = parts[1].strip()
                rt_str = parts[2].strip()
                try:
                    rd = parse_register(rd_str)
                    rs = parse_register(rs_str)
                    rt = parse_register(rt_str)
                except ValueError as e:
                    print("[Error] " + str(e))
                    return
                code_val = assemble_r_type(funct, rs, rt, rd, 0)
                memory[offset_in_mem:offset_in_mem+4] = to_big_endian_bytes(code_val)

        elif inst_lower in OPCODES:
            opcode = OPCODES[inst_lower]
            if inst_lower == 'j':
                label_str = op_str.strip()
                if label_str not in symbol_table:
                    print("[Error] Undefined label '" + label_str + "' in: " + orig_line)
                    return
                label_addr = symbol_table[label_str]
                target = (label_addr >> 2) & 0x03FFFFFF
                code_val = assemble_j_type(opcode, target)
                memory[offset_in_mem:offset_in_mem+4] = to_big_endian_bytes(code_val)
            elif inst_lower in ['beq', 'bne']:
                parts = op_str.split(',')
                if len(parts) != 3:
                    print("[Error] invalid format: " + orig_line)
                    return
                rs_str = parts[0].strip()
                rt_str = parts[1].strip()
                label_str = parts[2].strip()
                if label_str not in symbol_table:
                    print("[Error] Undefined label '" + label_str + "' in: " + orig_line)
                    return
                try:
                    rs = parse_register(rs_str)
                    rt = parse_register(rt_str)
                except ValueError as e:
                    print("[Error] " + str(e))
                    return
                label_addr = symbol_table[label_str]
                branch_offset = (label_addr - (inst_addr + 4)) >> 2
                if branch_offset < -32768 or branch_offset > 32767:
                    print("[Warning] branch offset out of 16-bit range: " + str(branch_offset))
                code_val = assemble_i_type(opcode, rs, rt, branch_offset)
                memory[offset_in_mem:offset_in_mem+4] = to_big_endian_bytes(code_val)
            elif inst_lower in ['lw', 'sw']:
                parts = op_str.split(',')
                if len(parts) != 2:
                    print("[Error] invalid format: " + orig_line)
                    return
                rt_str = parts[0].strip()
                mem_str = parts[1].strip()
                try:
                    before_paren = mem_str.split('(')[0].strip()
                    inside_paren = mem_str.split('(')[1].strip()  # e.g. "$2)"
                    inside_paren = inside_paren[:-1].strip()      # remove ")"
                    rt = parse_register(rt_str)
                    rs = parse_register(inside_paren)
                    offset_val = int(before_paren)
                except Exception as e:
                    print("[Error] cannot parse lw/sw: " + orig_line + " => " + str(e))
                    return
                code_val = assemble_i_type(opcode, rs, rt, offset_val)
                memory[offset_in_mem:offset_in_mem+4] = to_big_endian_bytes(code_val)
            elif inst_lower == 'addi':
                parts = op_str.split(',')
                if len(parts) != 3:
                    print("[Error] invalid format: " + orig_line)
                    return
                rt_str = parts[0].strip()
                rs_str = parts[1].strip()
                imm_str = parts[2].strip()
                try:
                    rt = parse_register(rt_str)
                    rs = parse_register(rs_str)
                    imm_val = int(imm_str)
                except Exception as e:
                    print("[Error] invalid addi: " + str(e))
                    return
                if imm_val < -32768 or imm_val > 65535:
                    print("[Warning] addi immediate out of 16-bit range: " + str(imm_val))
                code_val = assemble_i_type(opcode, rs, rt, imm_val)
                memory[offset_in_mem:offset_in_mem+4] = to_big_endian_bytes(code_val)
            elif inst_lower == 'lui':
                parts = op_str.split(',')
                if len(parts) != 2:
                    print("[Error] invalid format: " + orig_line)
                    return
                rt_str = parts[0].strip()
                imm_str = parts[1].strip()
                try:
                    rt = parse_register(rt_str)
                except ValueError as e:
                    print("[Error] " + str(e))
                    return
                try:
                    if imm_str.startswith("__upper16__(") and imm_str.endswith(")"):
                        label_str = imm_str[len("__upper16__("):-1].strip()
                        if label_str not in symbol_table:
                            print("[Error] Undefined label '" + label_str + "' in: " + orig_line)
                            return
                        addr = symbol_table[label_str]
                        imm_val = (addr >> 16) & 0xFFFF
                    else:
                        imm_val = int(imm_str)
                except Exception as e:
                    print("[Error] invalid lui immediate: " + str(e))
                    return
                code_val = assemble_i_type(opcode, 0, rt, imm_val)
                memory[offset_in_mem:offset_in_mem+4] = to_big_endian_bytes(code_val)
            elif inst_lower == 'ori':
                parts = op_str.split(',')
                if len(parts) != 3:
                    print("[Error] invalid format: " + orig_line)
                    return
                rt_str = parts[0].strip()
                rs_str = parts[1].strip()
                imm_str = parts[2].strip()
                try:
                    rt = parse_register(rt_str)
                    rs = parse_register(rs_str)
                except ValueError as e:
                    print("[Error] " + str(e))
                    return
                try:
                    if imm_str.startswith("__lower16__(") and imm_str.endswith(")"):
                        label_str = imm_str[len("__lower16__("):-1].strip()
                        if label_str not in symbol_table:
                            print("[Error] Undefined label '" + label_str + "' in: " + orig_line)
                            return
                        addr = symbol_table[label_str]
                        imm_val = addr & 0xFFFF
                    else:
                        imm_val = int(imm_str)
                except Exception as e:
                    print("[Error] invalid ori immediate: " + str(e))
                    return
                code_val = assemble_i_type(opcode, rs, rt, imm_val)
                memory[offset_in_mem:offset_in_mem+4] = to_big_endian_bytes(code_val)
            else:
                print("[Error] Unimplemented instruction: " + inst_lower)
                return
        else:
            print("[Error] Unrecognized instruction line: " + orig_line)
            return

    try:
        with open(out_filename, 'wb') as out_f:
            out_f.write(memory)
        print("Assembled '" + in_filename + "' => '" + out_filename + "'")
    except IOError:
        print("Failed to write output file: " + out_filename)

def main():
    if len(sys.argv) < 2:
        print("Usage: python assembler.py file1.asm file2.asm ...")
        sys.exit(0)
    for asmfile in sys.argv[1:]:
        base, ext = os.path.splitext(asmfile)
        if ext.lower() == '.asm':
            out_filename = base + ".out"
        else:
            out_filename = asmfile + ".out"
        assemble_file(asmfile, out_filename)

if __name__ == "__main__":
    main()
