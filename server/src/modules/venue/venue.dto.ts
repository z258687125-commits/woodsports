import { IsString, IsOptional, MaxLength, IsNumber } from 'class-validator';

export class CreateVenueDto {
  @IsString() @MaxLength(100)
  name: string;

  @IsString() @IsOptional() @MaxLength(200)
  address?: string;

  @IsString() @IsOptional() @MaxLength(20)
  phone?: string;

  @IsString() @IsOptional()
  description?: string;

  @IsString() @IsOptional()
  openTime?: string;

  @IsString() @IsOptional()
  closeTime?: string;
}

export class UpdateVenueDto {
  @IsString() @IsOptional() @MaxLength(100)
  name?: string;

  @IsString() @IsOptional() @MaxLength(200)
  address?: string;

  @IsString() @IsOptional() @MaxLength(20)
  phone?: string;

  @IsString() @IsOptional()
  description?: string;

  @IsString() @IsOptional()
  openTime?: string;

  @IsString() @IsOptional()
  closeTime?: string;
}
